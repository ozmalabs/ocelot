#!/usr/bin/env python3
"""Measure installed providers and native rewrite activity on disposable worlds.

Run from a checkout with the local engine built. No requests reach external
services. A successful probe shows the named behavior only. An untouched
slot during a probe says nothing about its value on other inputs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import contextlib
import hashlib
import json
import os
from pathlib import Path
import site
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CONVERSATION = ("conversation", "extended_conversation", "after_readers")
CODING = ("coding", "after_coding_readers")
CODING_SEEDS = (
    "code_constructions", "code_write_constructions", "write_shape_predication",
    "code_write_gap", "program_synthesis", "program_synthesis_grounding",
    "code_write_request_cues", "exact_families", "program_synthesis_opgrammar",
    "mbpp_exemplars", "binding_transfer", "function_practice",
)
PROFILES = ("core", "cognition", "chat", *CONVERSATION, *CODING, "bulk")
TESTS = ("tests/test_boot_utilisation.py", "tests/test_seed_installation.py",
         "tests/test_profile_readers.py", "tests/test_engine_provenance_migrated.py",
         "tests/test_repository_coding.py", "tests/test_ocelot_api_process.py")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def native_identity():
    from domains import engine_provenance as ep
    ep.ensure_tree_engine(str(ROOT))
    p = ep.assert_measuring_engine(str(ROOT))
    record = json.loads(Path(p["native_path"]).with_name("_native.build.json").read_text())
    if (p["sha256"] != record["engine_sha256"]
            or p["source_fingerprint"] != record["source_fingerprint"]
            or ep.rust_source_hashes(str(ROOT)) != record["files"]):
        raise RuntimeError("The loaded engine, its build record and checkout must agree")
    return {"binary_sha256": p["sha256"], "source_sha256": p["source_fingerprint"]}


def manifest_closure(requested):
    from substrate.boot_core import _manifest
    ids = set()
    todo = list(requested)
    while todo:
        name = todo.pop()
        if name == "core" or name in ids:
            continue
        manifest = _manifest(name)
        ids.add(manifest.get("id") or name)
        todo.extend(manifest.get("depends_on", ()))
    return ids


def installation(world, expected, details=None):
    from substrate.seed_installation import agent_installs, rule_slot_owners
    records = agent_installs(world.s, world.agent)
    names = world.inner.rule_names()
    owners = rule_slot_owners(world.s, names)
    providers = {}
    for sid, node in sorted(records.items()):
        attrs = world.s.node(node)["attrs"]
        providers[sid] = {
            "mode": attrs["install_mode"], "version": attrs["version"],
            "manifest_digest": attrs["manifest_digest"],
            "rules": attrs.get("installed_rules", 0),
        }
    if details is not None:
        details["providers"] = providers
    counts = Counter(names)
    return {
        "selected": len(expected), "installed": len(records),
        "receipt_edges": len(world.s.neighbours(world.agent, "has_seed_install")),
        "missing": sorted(set(expected) - set(records)),
        "unexpected": sorted(set(records) - set(expected)),
        "modes": dict(Counter(provider["mode"] for provider in providers.values())),
        "manifest_set_sha256": digest(providers),
        "rule_slots": len(names), "rule_names_sha256": digest(sorted(names)),
        "shared_names": {k: v for k, v in counts.items() if v > 1},
        "unattributed_slots": [i for i in range(len(names)) if not owners.get(i)],
        "nodes": world.s.node_count(), "edges": world.s.edge_count(),
    }


def activity(costs, owners, details=None, *, rules):
    """Join native counts to the same slot's scheduling fields, including repeated names."""
    if len(costs) != len(rules):
        raise ValueError("rule store changed between cost and metadata reads")
    observed = set()
    productive = set()
    slots = []
    for slot, (name, _, processed, progress) in enumerate(costs):
        rule = rules[slot]
        if rule["name"] != name:
            raise ValueError(f"rule cost and metadata disagree at slot {slot}")
        owner = owners.get(slot) or None
        if processed:
            observed.add(slot)
        if progress:
            productive.add(slot)
        if details is not None:
            slots.append({"slot": slot, "name": name, "provider": owner,
                          "area": rule.get("area"), "latency_class": rule.get("latency_class"),
                          "processed": processed, "progress": progress})

    def providers(indices):
        return sorted({owners[i] for i in indices if owners.get(i)})

    def non_hard_areas(indices):
        return sorted({rules[i]["area"] for i in indices
                       if rules[i].get("area") and rules[i].get("latency_class") != "hard_realtime"})

    if details is not None:
        details["probed_slots"] = slots
    return {
        "processed_slots": len(observed), "progressing_slots": len(productive),
        "processed_providers": len(providers(observed)),
        "progressing_providers": providers(productive),
        "processed_non_hard_areas": non_hard_areas(observed),
        "progressing_non_hard_areas": non_hard_areas(productive),
        "progress_without_receipt": [costs[i][0] for i in sorted(productive) if not owners.get(i)],
    }


def loader_summary(report, seed_dir):
    """Distinguish an explicitly separate installer from an absent provider."""
    on_demand = []
    missing = []
    for sid, dep in report.get("unresolved_dependencies", ()):
        path = seed_dir / f"{dep}.json"
        declaration = {}
        if path.parent == seed_dir and path.is_file():
            try:
                declaration = json.loads(path.read_bytes())
            except (OSError, ValueError):
                pass
        if (isinstance(declaration, dict) and declaration.get("id", dep) == dep
                and declaration.get("self_load_only") is True):
            on_demand.append((sid, dep))
        else:
            missing.append((sid, dep))
    selection = report.get("selection", {})
    return {
        "failed": list(report.get("failed") or ()),
        "provider_errors": {k: v for k, v in report.items() if k.endswith("_failed") and v},
        "reused": len(report.get("reused_seed_ids") or ()),
        "unresolved": {k: v for k, v in selection.get("unresolved", {}).items() if v},
        "on_demand_dependencies": sorted(on_demand),
        "unresolved_dependencies": sorted(missing),
        "unresolved_content_references": report.get("unresolved_content_references", []),
        "unresolved_relations": report.get("relations_unresolved", 0),
        "rules_skipped": report.get("rules_skipped", []),
        "selection_complete": report.get("selection_complete", True),
        "frozen_closure_error": report.get("frozen_closure_error"),
    }


def failures(result):
    boot = result["boot"]
    loader = result.get("loader", {})
    errors = [key for key in ("missing", "unexpected", "unattributed_slots") if boot[key]]
    if not boot["selected"] or not boot["rule_slots"]:
        errors.append("empty_installation")
    if boot.get("receipt_edges") != boot.get("installed"):
        errors.append("receipt_count")
    if any(not stage["passed"] for stage in result.get("reader_boots", [])):
        errors.append("reader_boots")
    errors.extend(key for key in (
        "failed", "provider_errors", "unresolved", "unresolved_dependencies", "unresolved_content_references",
        "unresolved_relations", "rules_skipped", "frozen_closure_error",
    ) if loader.get(key))
    if not loader.get("selection_complete", True):
        errors.append("incomplete_selection")
    if "repeat" in result and not result["repeat"]["passed"]:
        errors.append("repeat")
    for key in ("repeat_identical", "restored_and_reused"):
        if not result.get(key, True):
            errors.append(key)
    if "activity" in result:
        probe_result = result["activity"]
        if not probe_result["passed"] or not probe_result["progressing_slots"]:
            errors.append("probe")
        if probe_result["progress_without_receipt"]:
            errors.append("progress_without_receipt")
    return errors


def coding_readers(world):
    from domains import code_reading, code_writing, code_write_growth, prog_synthesis
    from substrate.boot_core import ensure_native_seeds
    ensure_native_seeds(world.s, world.agent, ("binding_transfer", "function_practice"))
    code_reading.ensure_codebook(world)
    code_writing.ensure_write_codebook(world)
    code_write_growth.ensure_growth_rules(world)
    prog_synthesis.ensure_program_synthesis(world.s, world.inner, world.agent, load_bigrams=False)


def load_selection(world, profile):
    from substrate.boot_all import load_all_seeds
    from substrate.boot_profiles import load_conversation_seed_profile
    if profile == "bulk":
        return load_all_seeds(world)
    if profile in CODING:
        report = load_all_seeds(world, seed_ids=CODING_SEEDS)
        coding_readers(world)
        return report
    return load_conversation_seed_profile(world, content_keys=("hello",))


def repeat_load(world, profile, selected, first):
    """Allow exactly one new observation of the load, without new payload."""

    def observations():
        return set(world.inner.neighbours(world.agent, "observed_boot"))

    previous = observations()
    report = load_selection(world, profile)
    observed = observations() - previous
    complete = [n for n in observed if world.s.node(n)["type"] == "BootCycle"
                and world.s.node(n)["attrs"].get("status") == "complete"]
    after = installation(world, selected)
    expected = dict(first, nodes=first["nodes"] + 1, edges=first["edges"] + 1)
    changed = sorted(k for k in expected if expected[k] != after[k])
    loader = loader_summary(report, ROOT / "seeds")
    errors = failures({"boot": after, "loader": loader})
    return {
        "observations": len(observed), "completed": len(complete), "reused": loader["reused"],
        "unexpected_changes": changed, "failures": errors,
        "passed": len(complete) == len(observed) == 1 and not changed and not errors,
    }


def probe_transfer(world):
    """Two observed calls. Only a further call in a different file counts."""
    from substrate_rs import NodeID

    example = world.preview_working_edits(
        "send.py", "post(b, a, b)\npost(d, c, d)\n", parent="send(a, b)\nsend(c, d)\n")
    lesson, = example["lesson_ids"]
    result = world.preview_working_edits(
        "batch.py", "send(left, right)\nlog(left, right)\n", lesson_id=lesson)
    before, after = (world.s.neighbours(NodeID(r["request_id"]), "used_binding_pattern")
                     for r in (example, result))
    expected = b"post(right, left, right)\nlog(left, right)\n"
    return (result["changed"] == [1] and result["after"] == hashlib.sha256(expected).hexdigest()
            and "+post(right, left, right)\n" in result["patch"]
            and len(before) == 1 and before == after)


def probe_edit_answer(world):
    """A single answer on one file must transfer to a second and survive a later recall."""
    try:
        given = world.preview_working_edits(
            "a.py", "note(a, b)\npost(0, a)\npost(0, b)\n",
            parent="log(a)\nsend(a, 0)\nsend(b, 0)\n", unit="call/argument_list")
        if len(given.get("grouping", {}).get("used", ())) != 2:
            return False
        sources = {"b.py": "send(customer, 1)\n", "c.py": "send(batch, 2)\nlog(c)\n"}
        first = world.preview_working_files(sources, lesson_id=given["lesson_ids"][0])
        options = [q for q in first["questions"] if "options" in q]
        if first["patch"] or len(options) != 1 or len(options[0]["covers"]) != 2:
            return False
        answer = world.answer_working_files(sources, first["request_id"], "fixed")
        fresh = world.preview_working_edits("d.py", "send(group, 3)\n", lesson_id=given["lesson_ids"][0])
    except ValueError:
        return False
    expected = [b"post(0, customer)\n", b"post(0, batch)\nlog(c)\n"]
    return (answer["changed"] == ["b.py:1", "c.py:1"] and answer["answered_site"]["path"] == "b.py"
            and [v["after"] for v in answer["files"]] == [hashlib.sha256(v).hexdigest() for v in expected]
            and len(answer.get("grouping", {}).get("used", ())) == 3
            and fresh["after"] == hashlib.sha256(b"post(0, group)\n").hexdigest())


def probe_declined_edit(world):
    """An exclusion must survive a second, contradictory reply to the same question."""
    from substrate_rs import NodeID

    path, source = "client.py", "send(customer, 1)\n"
    try:
        demo = world.preview_working_edits(
            "trial.py", "post(0, a)\npost(0, b)\n", parent="send(a, 0)\nsend(b, 0)\n",
            unit="call/argument_list")
        lesson, = demo["lesson_ids"]
        first = world.preview_working_edits(path, source, lesson_id=lesson)
        question, = first["questions"]
        if first["patch"] or set(question.get("options", ())) != {"carry", "fixed", "keep"}:
            return False
        kept = world.answer_working_edit(path, source, first["request_id"], "keep")
    except ValueError:
        return False
    key = NodeID(lesson)
    exclusions = world.s.neighbours(key, "binding_keep")
    prior = set(world.s.neighbours(key, "binding_request"))
    try:
        world.answer_working_edit(path, source, first["request_id"], "fixed")
    except ValueError:
        # The adapter also raises when no rule ran. Require the graph's refusal.
        replies = set(world.s.neighbours(key, "binding_request")) - prior
        if len(replies) != 1:
            return False
        reply = replies.pop()
    else:
        return False
    again = world.preview_working_edits(path, source, lesson_id=lesson)
    return (not kept["patch"] and not again["patch"] and not again["questions"]
            and len(exclusions) == 1 and world.s.neighbours(key, "binding_keep") == exclusions
            and len(world.s.neighbours(key, "binding_example")) == 2
            and world.s.neighbours(reply, "answers_binding") == [NodeID(first["request_id"])]
            and world.s.node(reply)["attrs"]["status"] == "stale_question")


def probe_linked_edit(world):
    """Find a paired lesson by the first change and transfer a value to a new role."""
    shown = world.preview_working_edits(
        "labels.py", 'read("one", "here")\nsend(1, here)\nread("two", "there")\nsend(2, there)\n',
        parent='read("one")\nsend(1)\nread("two")\nsend(2)\n', teach_pairs=[("1", "2"), ("3", "4")])
    observations = dict(path="next.py", parent='read("three")\nsend(3)\n',
                        working='read("three", "away")\nsend(3)\n', follow_site="1")
    prompt = world.preview_working_edits(**observations)
    answer = world.preview_working_edits(**observations, target_sites=["2"])
    expected = b'read("three", "away")\nsend(3, away)\n'
    return (not prompt["patch"] and prompt["questions"] == [{"candidates": [{"line": 2}]}]
            and shown["lesson_ids"][0] in prompt["lesson_ids"] == answer["lesson_ids"]
            and answer["changed"] == [2] and answer["after"] == hashlib.sha256(expected).hexdigest())


def probe_keyed_changes(world):
    """Two changes in one file must reach distinct rows in a different order."""
    unit = "tuple/*"
    first = "('Tea',)\n('Tea', 'black')\n('Jam',)\n('Jam', 'plum')\n"
    done = "('Tea', 'green')\n('Tea', 'black green')\n('Jam', 'rose')\n('Jam', 'plum rose')\n"
    world.preview_working_edits("orders.py", done, parent=first, unit=unit, teach_pairs=[("1", "2"), ("3", "4")])
    table = "[('Pie', 'hot'),\n ('Milk', 'cold'),\n ('Berry', 'sweet')]\n"
    parent = {"keys.py": "('Berry',)\n('Pie',)\n", "index.py": table}
    current = {**parent, "keys.py": "('Berry', 'red')\n('Pie', 'sour')\n"}
    answer = world.preview_working_files(current, parents=parent, unit=unit, follow_keys=True)
    expected = b"[('Pie', 'hot sour'),\n ('Milk', 'cold'),\n ('Berry', 'sweet red')]\n"
    duplicate = table + "('Pie', 'fresh')\n"
    held = world.preview_working_files({**current, "index.py": duplicate},
                                       parents={**parent, "index.py": duplicate}, unit=unit, follow_keys=True)
    return (answer["changed"] == ["index.py:3", "index.py:1"]
            and answer["files"][1]["after"] == hashlib.sha256(expected).hexdigest()
            and held["pattern"] == "unresolved_changes" and not held["patch"])


def probe_corresponding_rows(world):
    """Match part of a longer list, approve an insertion and contradict it with a check."""
    path = f"tints{len(world.s.nodes('BindingRows'))}.py"
    entries = 'palette = [\n    "lime",\n    "cyan",\n    "red",\n]\n'
    uses = "reserve(blue, blue)\nreserve(cyan, cyan)\nreserve(lime, lime)\nreserve(red, red)\n"
    edited = entries.replace('    "cyan"', '    "indigo",\n    "cyan"')
    try:
        wrong = uses.replace("(cyan, cyan)", "(cyan, red)")
        blocked = world.preview_working_edits(path, edited + wrong, parent=entries + wrong, follow_rows=True)
        first = world.preview_working_edits(path, edited + uses, parent=entries + uses, follow_rows=True)
        if blocked["questions"] or blocked["patch"] or first["patch"] or len(first["questions"]) != 1:
            return False
        accepted = world.answer_working_edit(path, edited + uses, first["request_id"], "use")
        expected = edited + uses.replace("reserve(lime", "reserve(indigo, indigo)\nreserve(lime")
        if (accepted["changed"] != [9] or accepted["after"] != hashlib.sha256(expected.encode()).hexdigest()):
            return False

        def run(text):
            n = text.count("reserve(")
            return dict(suite_sha256=hashlib.sha256(b"at most four reservations").hexdigest(),
                        sources={path: hashlib.sha256(text.encode()).hexdigest()},
                        passed=["capacity"] if n <= 4 else [], failed=["capacity"] if n > 4 else [])

        check = world.record_code_checks(accepted["request_id"], parent=run(edited + uses), candidate=run(expected))
        again = world.preview_working_edits(path, edited + uses, parent=entries + uses, follow_rows=True)
    except ValueError:
        return False
    return (first.get("correspondence", {}).get("pairs") == 3 and check["status"] == "regressed"
            and not again["questions"] and not again["patch"]
            and [r["comparison_id"] for r in again.get("refutations", [])] == [check["comparison_id"]])


def probe_one_example(world):
    """Select the enclosing unit without a grammar name, then review a new file."""
    old = "def store(text):\n    report()\n    value = text.strip()\n    return save(value)\n"
    new = "def show(text):\n    if not text:\n        return\n    value = text.strip()\n    display(value)\n"

    def update(source):
        return source.replace("value = text", "from names import normalise\n\n    value = normalise(text)")

    try:
        shown = world.preview_working_edits("store.py", update(old), parent=old, within=True)
        if len(shown["lesson_ids"]) != 1 or shown.get("selection", {}).get("examples") != 1 or shown["patch"]:
            return False
        first = world.preview_working_edits("show.py", new, lesson_ids=shown["lesson_ids"], within=True)
        if first["patch"] or len(first["questions"]) != 1 or not first["questions"][0].get("trial"):
            return False
        result = world.answer_working_edit("show.py", new, first["request_id"], "use")
    except ValueError:
        return False
    return bool(result["patch"]) and result["after"] == hashlib.sha256(update(new).encode()).hexdigest()


def probe_contained_edit(world):
    """Find a complete pair inside another function and leave a nested decoy alone."""
    old = "def a():\n    load(x)\n    show(y)\ndef b():\n    load(z)\n    show(w)\n"
    new = "def a():\n    draw(y, x)\ndef b():\n    draw(w, z)\n"
    shown = world.preview_working_edits("pair.py", new, parent=old, unit="block/*")
    example = "def display(p, q):\n    begin()\n    load(p)\n    show(q)\n    end()\n"
    decoy = "def skip(p, q):\n    if p:\n        load(p)\n        show(q)\n    end()\n"
    query = dict(path="app.py", working=example + decoy, lesson_id=shown["lesson_ids"][0])
    whole = world.preview_working_edits(**query)
    prompt = world.preview_working_edits(**query, within=True)
    answer = world.preview_working_edits(**query, within=True, target_sites=["2", "7"])
    expected = "def display(p, q):\n    begin()\n    draw(q, p)\n    end()\n" + decoy
    return (not whole["patch"] and not prompt["patch"]
            and prompt["windows"] == [dict(line=2, column=5, first=3, last=4)]
            and answer["changed"] == [2] and answer["after"] == hashlib.sha256(expected.encode()).hexdigest())


def probe_subtree(world):
    """Keep the new argument list intact and repeat the chosen destination."""
    old = "place(a, box(1))\nplace(b, box(2, tags=['x']))\n"
    new = "record(a, box(1), a)\nrecord(b, box(2, tags=['x']), b)\n"
    source = "place(start, box(0))\nplace(stop, box(rows[j], **kw))\n"
    expected = "place(start, box(0))\nrecord(stop, box(rows[j], **kw), stop)\n"
    try:
        demo = world.preview_working_edits("show.py", new, parent=old, within=True)
        if demo.get("selection", {}).get("examples") != 2 or not demo["lesson_ids"]:
            return False
        options = dict(path="shelf.py", working=source, lesson_id=demo["lesson_ids"][0], within=True)
        asked = world.preview_working_edits(**options)
        answer = world.preview_working_edits(**options, target_sites=["2:1"])
    except ValueError:
        return False
    return (not asked["patch"] and [r["first"] for r in asked.get("windows", [])] == [1, 2]
            and answer["changed"] == [2] and answer["after"] == hashlib.sha256(expected.encode()).hexdigest())


def probe_chain(world):
    """Change a group through like operations, retaining the other operand at every level."""
    before = "emit(n ** x ** count(base))\nemit(m ** y ** count(base))\n"
    after = "emit(n ** twice(x))\nemit(m ** twice(y))\n"
    source = "emit(size(k) ** 3 ** power ** count(base))\nemit(n ** (m ** q ** count(base)))\n"
    expected = source.replace("power ** count(base)", "twice(power)")
    try:
        demo = world.preview_working_edits("powers.py", after, parent=before, within=True)
        if demo.get("pattern") != "supported" or not demo["lesson_ids"] or demo["patch"]:
            return False
        options = dict(lesson_id=demo["lesson_ids"][0], within=True)
        question = world.preview_working_edits("terms.py", source, **options)
        result = world.preview_working_edits("terms.py", source, **options, target_sites=["1:6"])
        again = world.preview_working_edits("terms.py", expected, **options)
    except ValueError:
        return False
    return (not question["patch"] and question["windows"] == [dict(line=1, column=6, first=1, last=1)]
            and result["after"] == hashlib.sha256(expected.encode()).hexdigest() and not again["windows"])


def probe_relocation(world):
    """Ask about moving a variable when the teacher always moved the same literal."""
    old = 'see(pack(base) + "tag" + a + b)\nsee(pack(base) + "tag" + c + d + e)\n'
    new = old.replace('pack(base) + "tag"', 'pack("tag")')
    path = "batch.py"
    current = "see(pack(base) + name + k)\nsee(pack(base) + name + m + n)\n"
    first = current.replace("pack(base) + name", "pack(name)", 1)
    goal = first.replace("pack(base) + name", "pack(name)")
    try:
        demo = world.preview_working_edits("show.py", new, parent=old, within=True)
        if demo.get("pattern") != "supported" or not demo["lesson_ids"] or demo["patch"]:
            return False
        opts = dict(lesson_id=demo["lesson_ids"][0], within=True)
        offer = world.preview_working_edits(path, current, **opts, target_sites=["1:5"])
        if offer["patch"] or len(offer["questions"]) != 1 or offer["questions"][0].get("options") != {
            "use": "pack(name)", "keep": "pack(base) + name"
        }:
            return False
        answer = world.answer_working_edit(path, current, offer["request_id"], "use")
        reused = world.preview_working_edits(path, first, **opts, target_sites=["2:5"])
    except ValueError:
        return False
    return (answer["after"] == hashlib.sha256(first.encode()).hexdigest() and not reused["questions"]
            and reused["after"] == hashlib.sha256(goal.encode()).hexdigest())


def probe_structure(world):
    """Infer a view that explains both the move and the repeated value."""
    old = "[p, 3, q]\n[entry.tag, 3, steps[i]]\n"
    new = "[q, 5, p, q]\n[steps[i], 5, entry.tag, steps[i]]\n"
    current = "[names[k], 3, box.size]\n[n, 4, key]\n[n, 3]\n"
    expected = "[box.size, 5, names[k], box.size]\n[n, 4, key]\n[n, 3]\n"
    try:
        shown = world.preview_working_edits("show.py", new, parent=old, unit="auto")
        if not shown.get("selection", {}).get("structures") or not shown["lesson_ids"] or shown["patch"]:
            return False
        args = dict(lesson_id=shown["lesson_ids"][0])
        proposed = world.preview_working_edits("orders.py", current, **args)
        repeat = world.preview_working_edits("orders.py", expected, **args)
    except ValueError:
        return False
    return (proposed["changed"] == [1] and proposed["after"] == hashlib.sha256(expected.encode()).hexdigest()
            and not repeat["patch"])


def probe_scope(world):
    """Ask about a distinguishing occurrence, then use the narrower lesson on new values."""
    before = "x = stage(a, b)\ny = stage(c, d)\nsave(a, b)\nstage(m, n)\n"
    after = before.replace("stage(a, b)", "emit(b, a)").replace("stage(c, d)", "emit(d, c)")
    source = "z = stage(e.key, f)\nstage(row, g)\n"
    expected = "z = emit(f, e.key)\nstage(row, g)\n"
    try:
        first = world.preview_working_edits("queue.py", after, parent=before, unit="auto")
        if (first["patch"] or len(first["questions"]) != 1 or first["questions"][0].get("line") != 4
                or not first["questions"][0].get("unit_scope")):
            return False
        answer = world.preview_working_edits("queue.py", after, parent=before, unit="auto",
                                             scope_answer=(first["request_id"], "no"))
        if answer["patch"] or len(answer["lesson_ids"]) != 1:
            return False
        reply = world.preview_working_edits("use.py", source, lesson_id=answer["lesson_ids"][0])
    except ValueError:
        return False
    return reply["changed"] == [1] and reply["after"] == hashlib.sha256(expected.encode()).hexdigest()


def probe_shared_scope(world):
    """An unrelated call leaves two live interpretations of a change."""
    before = "if ready(a): log(a)\nif ready(b): log(b)\n"
    after = "if above(a, 2): log(a)\nif above(b, 2): log(b)\n"
    source = "if ready(row[i]): show(i)\nif bool(ready(k)): show(k)\nx = ready(t)\n"
    expected = source.replace("ready(row[i])", "above(row[i], 2)")
    try:
        demo = world.preview_working_edits("checks.py", after, parent=before, unit="auto")
        if len(demo.get("shared_units", [])) != 2 or len(demo["lesson_ids"]) != 1 or demo["patch"]:
            return False
        args = dict(lesson_id=demo["lesson_ids"][0])
        proposal = world.preview_working_edits("next.py", source, **args)
        again = world.preview_working_edits("next.py", expected, **args)
    except ValueError:
        return False
    return (proposal["changed"] == [1] and proposal["after"] == hashlib.sha256(expected.encode()).hexdigest()
            and not again["patch"])


def probe_layout(world):
    """Keep the recipient's exact material between values on different records."""
    before = "left(a, b)\nleft(\n  c,\n  d,\n)\n"
    after = "right(b, a)\nright(\n  d,\n  c,\n)\n"
    source = "left(first,  shelf[n],)\nleft(\n\ta, # label\n\tb\n)\nleft(x,y)\nleft(*args, c)\nleft(m, b=k)\n"
    expected = source.replace("left(first,  shelf[n],)", "right(shelf[n],  first,)").replace("left(x,y)", "right(y,x)")
    try:
        demo = world.preview_working_edits("positions.py", after, parent=before, unit="auto")
        if not demo.get("selection", {}).get("separators") or len(demo["lesson_ids"]) != 1 or demo["patch"]:
            return False
        args = dict(lesson_id=demo["lesson_ids"][0])
        proposal = world.preview_working_edits("markers.py", source, **args)
        again = world.preview_working_edits("markers.py", expected, **args)
        world.preview_working_edits("more.py", "right(k, *items)\n", parent="left(*items, k)\n", **args)
        further = world.preview_working_edits("markers.py", expected, **args)
        extended = expected.replace("left(*args, c)", "right(c, *args)")
    except ValueError:
        return False
    return (proposal["changed"] == [1, 6] and proposal["after"] == hashlib.sha256(expected.encode()).hexdigest()
            and not again["patch"] and further["changed"] == [7]
            and further["after"] == hashlib.sha256(extended.encode()).hexdigest())


def probe_frame(world):
    """Find an inner value without a syntax name and preserve it on a different record."""
    before = 'draw(dot("k", 2)).open()\ndraw(dot("v", 2)).open()\n'
    source = 'draw(dot("π", 81)).open()\ndraw(ray("π", 81)).open()\n'
    after = before.replace(")).open()", "), True).show()")
    expected = source.replace(")).open()", "), True).show()", 1)
    try:
        demo = world.preview_working_edits("sample.py", after, parent=before, unit="auto")
        if not demo["lesson_ids"] or not demo["selection"].get("frame") or demo["patch"]:
            return False
        reply = world.preview_working_edits("shapes.py", source, lesson_id=demo["lesson_ids"][0])
    except ValueError:
        return False
    return reply["changed"] == [1] and reply["after"] == hashlib.sha256(expected.encode()).hexdigest()


def probe_context(world):
    """A value for an insertion comes from an unchanged neighbouring statement."""
    old = "def a(p):\n    begin()\n    run(p)\ndef b(q):\n    begin()\n    run(q)\n"
    new = "def a(p):\n    send(p)\n    begin()\n    run(p)\ndef b(q):\n    send(q)\n    begin()\n    run(q)\n"
    source = "class Work:\n    def do(self, item):\n        prepare()\n        begin()\n        run(item)\n"
    expected = source.replace("        begin()", "        send(item)\n        begin()")
    try:
        demo = world.preview_working_edits("show.py", new, parent=old, within=True)
        if demo["pattern"] != "supported" or not demo["lesson_ids"]:
            return False
        args = dict(lesson_id=demo["lesson_ids"][0], within=True)
        reply = world.preview_working_edits("run.py", source, **args)
        confirm = world.preview_working_edits("run.py", source, target_sites=["3:9"], **args)
        missing = world.preview_working_edits("run.py", source.replace("run(item)", "stop()"), **args)
    except ValueError:
        return False
    return (not reply["patch"] and reply.get("windows") == [dict(line=3, column=9, first=4, last=5)]
            and confirm["after"] == hashlib.sha256(expected.encode()).hexdigest()
            and not missing["patch"] and not missing.get("windows"))


def probe_extension(world):
    """Learn which operation gained a field, retaining arguments that vary."""
    def source(key, args="path, limit(a)", fun="send", local="mode"):
        return f"def present({local}):\n    {key}, detail = {fun}({args})\n    return {key}\n"

    def revised(text):
        return text.replace(")\n    return", ", mode=mode)\n    return")

    examples = {k + ".py": source(k) for k in ("east", "west")}
    try:
        taught = world.preview_working_files({k: revised(v) for k, v in examples.items()},
                                             parents=examples, unit="auto")
        if taught.get("pattern") != "supported" or len(taught["lesson_ids"]) != 1 or taught["patch"]:
            return False
        args = dict(lesson_id=taught["lesson_ids"][0])
        new = source("answer", "src, scale(h)")
        files = {"use.py": new, "skip.py": source("other", "src, scale(h)", "receive")}
        question = world.preview_working_files(files, **args)
        if (question["patch"] or len(question["questions"]) != 1
                or [p["path"] for p in question["questions"][0].get("covers", ())] != ["use.py"]):
            return False
        result = world.answer_working_files(files, question["request_id"], "carry")
        fresh = source("reply", "file, bound(j)")
        reused = world.preview_working_edits("again.py", fresh, **args)
        missing = world.preview_working_edits("stop.py", fresh.replace("mode", "unused"), **args)
    except ValueError:
        return False
    return (result["changed"] == ["use.py:2"] and reused["changed"] == [2]
            and reused["after"] == hashlib.sha256(revised(fresh).encode()).hexdigest()
            and not missing["patch"] and any(q.get("exception") == "reserved" for q in missing["questions"]))


def probe_two_changes(world):
    """The inserted declaration and its later use must travel together."""
    def source(name, variable, gap):
        return (f"from __future__ import annotations\n\nimport {name}\n\n{gap}"
                f"def emit(q, path):\n    {variable} = q.add([path, {name}])\n    return {variable}\n")

    def revised(text):
        return text.replace("\n\nimport ", "\n\nfrom ui import post\nimport ").replace("q.add(", "post(q, ")

    examples = {"a.py": source("math", "i", ""), "b.py": source("os", "reply", "level = 0\n\n")}
    new = source("sys", "job", "def first(): return 1\n\n")
    try:
        taught = world.preview_working_files({k: revised(v) for k, v in examples.items()},
                                             parents=examples, within=True)
        if taught.get("pattern") != "supported" or len(taught["lesson_ids"]) != 1 or taught["patch"]:
            return False
        args = dict(lesson_id=taught["lesson_ids"][0], within=True)
        done = world.preview_working_edits("c.py", new, **args)
        unrelated = world.preview_working_edits("d.py", new.replace("q.add", "q.sign"), **args)
        repeated = world.preview_working_edits("e.py", revised(new), **args)
    except ValueError:
        return False
    return (done["changed"] == [1] and done["after"] == hashlib.sha256(revised(new).encode()).hexdigest()
            and not unrelated["patch"] and not repeated["patch"])


def probe_members(world):
    """Learn an additional member and retain a fresh record's values and delimiters."""
    before = "a = {'x': one, 'y': 2}\nb = {'x': two, 'y': 5}\n"
    after = before.replace(", 'y'", ", 'z': UP, 'y'")
    source = ("c = {'x': at(i),'y': 8,}\nd = {'a': 1,'y': 2}\n"
              "def f(UP):\n    c = {'x': left, 'y': right}\n")
    expected = source.replace("at(i),", "at(i),'z': UP,")
    try:
        demo = world.preview_working_edits("axes.py", after, parent=before, unit="auto")
        if demo.get("method") != "member" or len(demo["lesson_ids"]) != 1 or demo["patch"]:
            return False
        proposal = world.preview_working_edits("plot.py", source, lesson_id=demo["lesson_ids"][0])
    except ValueError:
        return False
    return (proposal["changed"] == [1] and proposal["after"] == hashlib.sha256(expected.encode()).hexdigest()
            and any(q.get("exception") == "reserved" and q.get("line") == 4 for q in proposal["questions"]))


def probe_neighbours(world):
    """One reviewed insertion between variable words, plus an unrelated use of the same word."""
    before = 'put --root north --count 3 --name a\nput "$APP" --root east --count 8 --name b\n'
    after = before.replace(" --count", ' --format "$MODE" --count')
    source = 'copy --count 1\nput --root "two words" --count $(total) --name file\n'
    expected = source.replace(' --count $(', ' --format "$MODE" --count $(')
    try:
        demo = world.preview_working_edits("show.sh", after, parent=before, unit="command/*", within=True)
        if not demo["lesson_ids"] or demo["patch"]:
            return False
        use = world.preview_working_edits("job.bash", source, lesson_id=demo["lesson_ids"][0], within=True)
        options = use.get("scope_options", {})
        if use["patch"] or options.get("fixed") != ["--root ", " --count ", " --name"]:
            return False
        answer = world.answer_working_edit("job.bash", source, use["request_id"], "group-1")
    except ValueError:
        return False
    return answer["changed"] == [2] and answer["after"] == hashlib.sha256(expected.encode()).hexdigest()


def probe_working_sequence(world):
    """Isolate a change in a larger method, review one peer and transfer to a third."""
    first = "def a():\n    enter()\n    load(x)\n    show(y)\n    stop()\n"
    second = "\ndef b():\n    start()\n    load(z)\n    show(w)\n    exit()\n"
    current = first.replace("load(x)\n    show(y)", "draw(y, x)") + second
    try:
        query = world.preview_working_edits(
            "pair.py", current, parent=first + second, unit="function_definition.body/*",
            within=True, target_sites=["7"])
        if (query.get("taught_parts") != [dict(line=2, column=5, first=3, last=3)]
                or query["patch"] or not any(q.get("trial") for q in query["questions"])):
            return False
        approved = world.answer_working_edit("pair.py", current, query["request_id"], "use")
        target = "def c():\n    begin()\n    load(p)\n    show(q)\n    end()\n"
        more = world.preview_working_edits("later.py", target, within=True, target_sites=["2"],
                                           lesson_id=query["lesson_ids"][0])
    except ValueError:
        return False
    expected = target.replace("load(p)\n    show(q)", "draw(q, p)")
    return (approved["changed"] == [7] and more["changed"] == [2]
            and more["after"] == hashlib.sha256(expected.encode()).hexdigest())


def probe_new_label(world):
    """Choose a unit from one example and ask about the name in added text."""
    original = "open_file(book)\nopen_file(memo)\nopen_file(sheet)\n"
    working = original.replace("book)", 'book, "read book")')
    try:
        start = world.preview_working_edits("read.py", working, parent=original, unit="auto")
        if (start["patch"] or start.get("unit") != "call/*"
                or not any(q.get("word") for q in start["questions"])):
            return False
        response = world.answer_working_edit("read.py", working, start["request_id"], "carry")
        other = "open_file(page)\nclose_file(page)\nopen_file(read)\n"
        reused = world.preview_working_edits("more.py", other, lesson_id=start["lesson_ids"][0])
    except ValueError:
        return False
    expected = other.replace("page)", 'page, "read page")', 1)
    return (response["changed"] == [2, 3] and response["method"] == "word"
            and reused["changed"] == [1] and reused["after"] == hashlib.sha256(expected.encode()).hexdigest())


def probe_instruction(world):
    """Learn the order of unfamiliar words, then use the names the speaker supplies."""
    cue = f"nar{len(world.s.nodes('BindingPractice'))}"
    source = "pass_on(page)\nemit(place)\n"
    ask = f"{cue} emit ve pass_on"
    try:
        empty = world.preview_working_edits("next.py", source, instruction=ask)
        if empty["pattern"] != "unknown_instruction" or empty["patch"]:
            return False
        taught = world.preview_working_edits(
            "edit.py", "copy(number)\n", parent="write(number)\n", unit="call", instruction=f"{cue} copy ve write")
        lesson, = taught["lesson_ids"]
        follow = world.preview_working_edits("more.py", "bring(name)\n", lesson_id=lesson,
                                             instruction=f"{cue} read ve bring")
        if (follow["patch"] or len(follow["questions"]) != 1 or
                follow["questions"][0].get("options") != {"use": "read(name)", "keep": "bring(name)"}):
            return False
        approved = world.answer_working_edit("more.py", "bring(name)\n", follow["request_id"], "use")
        if approved["after"] != hashlib.sha256(b"read(name)\n").hexdigest():
            return False
        first = world.preview_working_edits("next.py", source, instruction=ask)
        other = world.preview_working_edits("next.py", source, instruction=f"{cue} pass_on ve emit")
        nested = "outer(pass_on(seed), pass_on(leaf))\n"
        scope = world.preview_working_edits("next.py", nested, instruction=ask)
        sites = [dict(line=1, column=c) for c in (7, 22)]
        if scope["patch"] or scope.get("scope_options", {}).get("groups") != [dict(choice="group-1", sites=sites)]:
            return False
        selected = world.answer_working_edit("next.py", nested, scope["request_id"], "group-1")
    except ValueError:
        return False
    return (first["lesson_ids"] == other["lesson_ids"] == [lesson]
            and selected["answered_sites"] == selected["changed_sites"] == sites
            and selected["after"] == hashlib.sha256(b"outer(emit(seed), emit(leaf))\n").hexdigest()
            and first["after"] == hashlib.sha256(source.replace("pass_on", "emit").encode()).hexdigest()
            and other["after"] == hashlib.sha256(source.replace("emit", "pass_on").encode()).hexdigest())


def probe_completion(world):
    """Leave the input and output blank in a learned phrase with the output first."""
    cue = f"mez{len(world.s.nodes('BindingPractice'))}"
    body = "mark(value)\npost(value)\ncheck(value)\n"
    target = body.replace("mark", "post")

    def observe(path, source):
        return dict(suite_sha256="a" * 64, sources={path: hashlib.sha256(source.encode()).hexdigest()},
                    passed=["ok"] if source == target else [], failed=[] if source == target else ["ok"])

    def trace(path, source):
        return observe(path, source), [dict(path=path, check="ok", lines=[1])]

    lesson = None
    try:
        for arg, old, new in (("x", "keep", "store"), ("y", "publish", "send")):
            given = world.preview_working_edits(
                "demo.py", f"{new}({arg})\n", parent=f"{old}({arg})\n", unit="call", lesson_id=lesson,
                instruction=f"{cue} {new} for {old}")
            lesson, = given["lesson_ids"]
        trial = world.complete_working_edit("next.py", body, f"{cue} ? for ?", checker=observe, coverage=trace)
    except ValueError:
        return False
    return (trial["status"] == "preview" and trial["instruction"] == f"{cue} post for mark"
            and trial["after"] == hashlib.sha256(target.encode()).hexdigest()
            and trial["completion"]["words"] == ["check", "post"]
            and trial["completion"]["location"] == dict(word="mark", failed=1, lines=[1]))


def probe_declaration(world):
    """Offer a learned name exchange only if the supplied files have no competing spelling."""
    cue = f"label{len(world.s.nodes('BindingPractice'))}"
    source = "class Order:\n    def cost(self): pass\n"
    words = f"{cue} price for cost"
    lesson = None
    try:
        for old, new in (("quantity", "amount"), ("time", "duration")):
            example = world.preview_working_edits(
                "demo.py", source.replace("cost", new), parent=source.replace("cost", old),
                unit="function_definition.name", instruction=f"{cue} {new} for {old}", lesson_id=lesson)
            lesson, = example["lesson_ids"]
        blocked = world.preview_working_files({"order.py": source, "ref.py": "a.cost()\n"}, instruction=words)
        if blocked["patch"] or blocked.get("scope_options"):
            return False
        request = world.preview_working_edits("order.py", source, instruction=words)
        if request["patch"] or not request.get("scope_options", {}).get("rename"):
            return False
        result = world.answer_working_edit("order.py", source, request["request_id"], "use")
    except ValueError:
        return False
    return (result["lesson_ids"] == [lesson] and result["changed_sites"] == [dict(line=2, column=9)]
            and result["after"] == hashlib.sha256(source.replace("cost", "price").encode()).hexdigest())


def probe_prerequisite(world):
    """A blocked request should identify a usable, incomplete instruction."""
    cue = f"offer{len(world.s.nodes('BindingPractice'))}"
    words = f"{cue} rows to client.push"
    source = "def send(a, b):\n    result = client.push(a)\n    return result\n"
    declaration = source.replace("a, b)", "a, b, *, rows=False)")
    expected = declaration.replace("push(a)", "push(a, rows=rows)")
    try:
        lesson = None
        for key, name, content in [("limit", "data.get", "item"), ("tag", "disk.read", "x, y, mark=x")]:
            old = f"def act({key}):\n    result = {name}({content})\n    return result\n"
            taught = world.preview_working_edits(
                "demo.py", old.replace(f"{content})", f"{content}, {key}={key})"), parent=old,
                instruction=f"{cue} {key} to {name}", unit="auto" if lesson is None else None, lesson_id=lesson)
            lesson, = taught["lesson_ids"]
        supplier = None
        for name, args, key, default in [("shop", "item", "cost", "None"), ("visit", "x, y, z", "fast", "True")]:
            old = f"def {name}({args}): pass\n"
            taught = world.preview_working_edits(
                "demo.py", old.replace("):", f", *, {key}={default}):"), parent=old,
                instruction=f"{cue} {name} key {key} default {default}",
                unit="auto" if supplier is None else None, lesson_id=supplier)
            supplier, = taught["lesson_ids"]
        blocked = world.preview_working_edits("service.py", source, instruction=words)
        question, = blocked["questions"]
        option = dict(lesson=supplier, words=[cue, "send", "key", "rows", "default", None])
        # The same world may know other ways to introduce this name.
        if blocked["patch"] or question.get("missing") != "rows" or option not in question.get("suggestions", []):
            return False
        offer = f"{cue} send key rows default False"
        first = world.preview_working_edits("service.py", source, instruction=offer)
        second = world.preview_working_edits("service.py", declaration, instruction=words)
        together = world.preview_dependent_edit("service.py", source, instruction=words, supply=offer)
    except ValueError:
        return False
    return (first["after"] == hashlib.sha256(declaration.encode()).hexdigest()
            and second["after"] == together["after"] == hashlib.sha256(expected.encode()).hexdigest()
            and together["steps"][0]["after"] == first["after"])


def checked_values(world, request, points):
    from substrate_rs import NodeID

    root = world.s.node(NodeID(request))["attrs"]["read_root"]
    for inputs, expected in points:
        term = {"type": "EvalSubgraph", "node": {"type": "Var", "name": "body"}}
        for i, value in enumerate(inputs if isinstance(inputs, tuple) else (inputs,)):
            term = {"type": "Let", "name": f"__arg{i}", "value": {"type": "Lit", "value": value}, "body": term}
        output = world.inner.evaluate(term, {"body": root})
        if type(output) is not type(expected) or output != expected:
            return False
    return True


def probe_condition(world):
    """Find a comparison by what it does, then ask what it should do at equality."""
    from domains.function_practice import PracticeError

    name = f"fits_{len(world.s.nodes('FunctionPractice'))}"
    work = ("def count(values, cap):\n    return sum(1 for end in values if cap != end)\n"
            "def keep(values, cap):\n    return [end for end in values if end == cap]\n")
    site = dict(working=work, path="room.py")
    labels = [dict(inputs=dict(cap=12, end=3), output=True), dict(inputs=dict(cap=4, end=9), output=False)]
    observations = [dict(row, output=False) for row in labels]
    try:
        first = world.learn_function(name, ["end", "cap"], labels, predicate=True, observed=observations, **site)
        ask = first.get("question")
        if not ask or first["patch"] or ask["inputs"]["end"] != ask["inputs"]["cap"]:
            return False
        result = world.answer_function(first["request_id"], True, **site)
    except PracticeError:
        return False
    return (first["location"] == result["location"] and len(result["location"]["candidates"]) == 2
            and result["site"]["line"] == 4 and result["site"]["expression"] == "end == cap"
            and first["baseline"]["failed"] == [0] and result["file_status"] == "preview"
            and "if end <= cap]" in result["patch"] and not result["validation"]["failed"]
            and checked_values(world, result["request_id"], [((8, 8), True), ((34, 6), False), ((-9, -4), True)]))


def probe_function_tests(world):
    """Compare two compatible filters, preserving one check and fixing another."""
    from domains.function_practice import PracticeError

    name = f"small_{len(world.s.nodes('FunctionPractice'))}"
    observations = [dict(inputs=dict(values=[1, 3], limit=2), output=[1]),
                    dict(inputs=dict(values=[2, 5], limit=3), output=[2])]
    body = f"def {name}(values, limit):\n    return [n for n in values if n < limit]\n"
    target = body.replace(" < ", " <= ")

    def check(path, source):
        ok = source == target
        return dict(sources={path: hashlib.sha256(source.encode()).hexdigest()},
                    suite_sha256=hashlib.sha256(b"inclusive limit").hexdigest(),
                    passed=["below", "equal"] if ok else ["below"], failed=[] if ok else ["equal"])

    try:
        draft = world.learn_function(name, ["values", "limit"], observations, collection=dict(fields=[["n", "integer"]]),
                                     path="sizes.py", working=body, checker=check)
    except PracticeError:
        return False
    return (draft["source"] == target and draft["file_status"] == "preview" and draft["checks"]["runs"] == 6
            and draft["search"]["matches"] == 2 and not draft["baseline"]["failed"]
            and checked_values(world, draft["request_id"], [(([0, 3, -4, 0], 0), [0, -4, 0])]))


def probe_function_group(world):
    """Require one joint outcome, then check both learned programs on different records."""
    from domains.function_practice import PracticeError

    i = len(world.s.nodes("FunctionPractice"))
    keys = ("title", "author")
    names = [f"read_{key}_{i}" for key in keys]
    observations = [dict(inputs=dict(books=[dict.fromkeys(keys, v)]), output=[v]) for v in ("one", "two")]
    specs = [dict(name=n, parameters=["books"], collection=dict(record="book"), examples=observations) for n in names]
    body = "".join(f"def {name}(books):\n    return []\n" for name in names)
    target = "".join(f'def {name}(books):\n    return [book["{key}"] for book in books]\n'
                     for name, key in zip(names, keys, strict=True))

    def check(path, source):
        ok = source == target
        return dict(sources={path: hashlib.sha256(source.encode()).hexdigest()},
                    suite_sha256=hashlib.sha256(b"book fields").hexdigest(),
                    passed=["empty", "both"] if ok else ["empty"], failed=[] if ok else ["both"])

    try:
        result = world.learn_functions(specs, path="books.py", working=body, checker=check)
        if (result["status"] != "draft" or not result["patch"] or len(result["lesson_ids"]) != 2
                or result["combinations"] != 4 or result["checks"]["runs"] != 10):
            return False
        trial = dict(title="River", author="Kim")
        extra = dict(title="Lake", author="Sam")
        for lesson, key in zip(result["lesson_ids"], keys, strict=True):
            confirm = world.challenge_function(lesson, [dict(inputs=dict(books=[trial]), output=[trial[key]])])
            if confirm["status"] != "confirmed" or not checked_values(
                    world, confirm["request_id"], [(([extra, trial],), [extra[key], trial[key]])]):
                return False
    except PracticeError:
        return False
    return True


def probe_records(world):
    """Observe a record schema, distinguish two keys and check repeated keys on recall."""
    from domains.function_practice import PracticeError

    name = f"index_{len(world.s.nodes('FunctionPractice'))}"
    rows = [dict(code=x, label=x, tags=[x]) for x in ("a", "b")]
    examples = [dict(inputs=dict(entries=[row]), output={row["code"]: row}) for row in rows]
    current = f"def page(view):\n    return {name}(view.items)\n"
    try:
        ask = world.learn_function(name, ["entries"], examples, collection=dict(record="item"))
        question = ask.get("question")
        if not question or question["behaviours"] != 2 or ask["source"]:
            return False
        answer = {row["code"]: row for row in question["inputs"]["entries"]}
        draft = world.answer_function(ask["request_id"], answer)
        lesson, = draft["lesson_ids"]
        witness = [*rows, dict(rows[0], tags=[], label="changed")]
        checks = [dict(inputs=dict(entries=witness), output={"a": witness[-1], "b": rows[1]})]
        confirm = world.challenge_function(lesson, checks)
        replay = world.recall_function(lesson, path="page.py", working=current, target_site=2)
    except PracticeError:
        return False
    record = dict(code="new", label="other", tags=["a", "b"])
    return (draft["status"] == "draft" and confirm["status"] == "confirmed" and replay["status"] == "recalled"
            and '+    return {item["code"]: item for item in view.items}' in replay["patch"]
            and checked_values(world, confirm["request_id"], [(([record],), {"new": record}), (([],), {})]))


def probe_collection(world):
    """Learn, confirm and recall a filter at a new call with different arguments."""
    from domains.function_practice import PracticeError

    name = f"allowed_{len(world.s.nodes('FunctionPractice'))}"
    layout = dict(fields=[["tag", "text"], ["n", "integer"]], zipped=True, tuple=True)
    inputs = dict(tags=["a", "b", "c"], sizes=[8, 4, 7], limit=6)
    smaller = dict(tags=["d", "e"], sizes=[-2, 5], limit=0)
    rows = [dict(inputs=inputs, output=["b"]), dict(inputs=smaller, output=["d"])]
    target = dict(path="panel.py", working=f"def panel(view, ends, cap):\n    return {name}(view.tags, ends, cap)\n",
                  target_site=2)
    try:
        result = world.learn_function(name, ["tags", "sizes", "limit"], rows, collection=layout,
                                      probes=[dict(inputs, limit=7)], **target)
        question = result.get("question")
        if not question or question["inputs"] != dict(inputs, limit=7) or result["source"]:
            return False
        reply = world.answer_function(result["request_id"], ["b", "c"], **target)
        lesson, = reply["lesson_ids"]
        confirmation = world.challenge_function(lesson, [dict(inputs=dict(inputs, limit=4), output=["b"])])
        current = f"def other(row, used, capacity):\n    return {name}(row.names, used, capacity)\n"
        recalled = world.recall_function(lesson, path="other.py", working=current, target_site=2)
    except PracticeError:
        return False
    fresh = [((["b", "b", "a"], [2, 2], 2), ("b", "b")), ((["x", "y"], [5, -3], -2), ("y",)),
             (([], [], -1), ())]
    return (reply["status"] == "draft" and not reply["validation"]["failed"]
            and "+    return tuple(tag for tag, n in zip(view.tags, ends) if n <= cap)" in reply["patch"]
            and confirmation["status"] == "confirmed" and recalled["status"] == "recalled"
            and recalled["search"]["tested"] == 0 and recalled["validation"] == confirmation["validation"]
            and "+    return tuple(tag for tag, n in zip(row.names, used) if n <= capacity)" in recalled["patch"]
            and checked_values(world, reply["request_id"], fresh)
            and checked_values(world, recalled["request_id"], fresh))


def probe_function(world):
    """Observe working code, challenge it and check reuse on independent inputs."""
    from domains.function_practice import PracticeError

    def rows(param, values, power=1):
        return [{"inputs": {param: x}, "output": (x * x + 1)**power} for x in values]

    run = str(len(world.s.nodes("FunctionPractice")))
    prior, target = "cost_" + run, "total_" + run
    data = [-4, -2, 0, 1, 3, 7]
    try:
        seen = world.learn_function(prior, ["x"], rows("x", data), path="cost.py",
                                    working=f"def {prior}(x): return x * x + 1\n")
        checked = world.challenge_function(seen["lesson_ids"][0], rows("x", [5, 6]))
        actual = world.learn_function(target, ["q"], rows("q", data, 2), path="billing.py",
                                      working=f"def {target}(q): return q\n")
    except PracticeError:
        return False
    if not (seen["file_status"] == "unchanged" and seen["search"]["halt_reason"] == "observed"
            and checked["reusable"] and actual["called"] and actual["file_status"] == "preview"
            and actual["patch"] and not actual["validation"]["failed"]):
        return False
    return checked_values(world, actual["request_id"], [(q, (q * q + 1)**2) for q in (-11, 12, 19)])


def probe_calculation(world):
    """The file lesson needs the confirmed cost function from probe_function."""
    before = "stock(8)\nlimit = 9\nuse(10)\nskip(11)\n"
    current = "stock(65)\nlimit = 82\nuse(10)\nskip(11)\n"
    try:
        review = world.preview_working_edits("inventory.py", current, parent=before, unit="auto")
        if (review["method"] != "computed" or not review.get("calculations") or review["patch"]
                or review["questions"] != [{"candidates": [{"line": 3, "column": 5}, {"line": 4, "column": 6}]}]):
            return False
        reply = world.preview_working_edits("inventory.py", current, lesson_id=review["lesson_ids"][0],
                                            target_sites=["3"])
    except ValueError:
        return False
    expected = current.replace("use(10)", "use(101)")
    return (reply["changed"] == [3] and "+use(101)" in reply["patch"]
            and reply["after"] == hashlib.sha256(expected.encode()).hexdigest())


def probe_checked_edit(world):
    """A wrong observation must lose to the computed behaviour of two callers."""
    from domains import binding_transfer, code_reading, practice_callers
    from substrate_rs import NodeID

    cue = f"var{len(world.s.nodes('BindingPractice'))}"
    path = "receipt.py"
    program_text = "def charge(n):\n    return n + {}\n\ndef bonus(n):\n    return n + {}\n"
    source = program_text.format(3, 3)
    wanted = {"charge": 13, "bonus": 10}

    def checks(text):
        report = dict(suite_sha256=hashlib.sha256(repr((7, wanted)).encode()).hexdigest(),
                      sources={path: hashlib.sha256(text.encode()).hexdigest()}, passed=[], failed=[])
        for name, expected in wanted.items():
            term = code_reading.read_function(world, text, name).get("term")
            if not term:
                raise ValueError("missing executable observation")
            actual = world.inner.evaluate(term, {"n": 7})
            report["passed" if actual == expected else "failed"].append(name)
        return report

    def ask(site):
        runs = [dict(name="charge", steps=[dict(site=site, actual=10, expected=13)])]
        return world.preview_working_edits(path, source, instruction=f"{cue} 3 for 6",
                                           observations=dict(sources=before["sources"], runs=runs))

    try:
        first = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n", unit="integer",
                                             instruction=f"{cue} 1 for 4")
        world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                    lesson_id=first["lesson_ids"][0], instruction=f"{cue} 2 for 5")
        before = checks(source)
        for site, program, verdict in [("5", program_text.format(3, 6), "regressed"),
                                       ("2", program_text.format(6, 3), "improved")]:
            proposal = ask(site)
            if not proposal["patch"] or proposal["after"] != hashlib.sha256(program.encode()).hexdigest():
                return False
            result = world.record_code_checks(proposal["request_id"], parent=before, candidate=checks(program))
            if result["status"] != verdict:
                return False
        repeated = ask("5")
        failures = repeated.get("refutations", ())
        if repeated["patch"] or len(failures) != 1 or failures[0]["regressed"] != ["bonus"]:
            return False

        # Ask for a different outcome at both callers. A third caller
        # must retain its value. Only the graph can ask to test pairs.
        wanted.update(bonus=13, fee=10)
        extra = "\ndef fee(n):\n    return n + 3\n"
        unseen = "\ndef pending(n): return n * 3\n"
        pair = world.preview_working_edits(path, source + extra + unseen, instruction=f"{cue} 3 for 6",
                                            checker=lambda _, text: checks(text))
        expect = hashlib.sha256((program_text.format(6, 6) + extra + unseen).encode()).hexdigest()
        warnings = pair["checks"].get("unchanged_outcomes", [])
        if (pair["after"] != expect or len(pair["checks"]["tested"]) != 10
                or len(warnings) != 1 or warnings[0]["comparisons"] != 4
                or warnings[0].get("probe") != dict(function="pending", inputs=dict(n=-1), outputs=[-6, -3])
                or pair["comparison"]["fixed"] != ["bonus", "charge"] or pair["comparison"]["preserved"] != 1):
            return False

        # One suite now needs two different instructions. Confirm
        # the composed bytes, including an unchanged third caller.
        wanted.update(bonus=15)
        extra += "\ndef partner(n): return charge(n)\n"
        steps = [f"{cue} 3 for 6", f"{cue} 5 for 8"]
        sequence = world.preview_edit_sequence(path, program_text.format(3, 5) + extra, steps,
                                               checker=lambda _, text: checks(text))
        expected = hashlib.sha256((program_text.format(6, 8) + extra).encode()).hexdigest()
        if (sequence["after"] != expected or sequence["comparison"]["fixed"] != ["bonus", "charge"]
                or sequence["comparison"]["preserved"] != 1):
            return False
        # None of the three observations included the partner.
        original = program_text.format(3, 5) + extra
        review = practice_callers.inspect(world, NodeID(sequence["request_id"]), path, original,
                                          program_text.format(6, 8) + extra, binding_transfer._checks(checks(original)), [])
        if [(r["caller"], r["target"]) for r in review["sites"]] != [("partner", "charge")]:
            return False
        wanted.update(charge=10)
        challenge = world.record_code_checks(sequence["request_id"], parent=checks(program_text.format(3, 5) + extra),
                                             candidate=checks(program_text.format(6, 8) + extra))
        wanted.update(charge=13)
        retry = world.preview_edit_sequence(path, program_text.format(3, 5) + extra, steps,
                                            checker=lambda _, text: checks(text))
        if (retry["patch"] or len(retry.get("refutations", ())) != 1 or challenge["regressed"] != ["charge"]
                or retry["refutations"][0]["comparison_id"] != challenge["comparison_id"]):
            return False

        # The only observable gain requires two distinct changes.
        # Ask each version for two values through the existing reader.
        def combined(path, text):
            terms = [code_reading.read_function(world, text, name)["term"] for name in ("charge", "bonus")]
            passed = sum(world.inner.evaluate(term, {"n": 7}) for term in terms) == 28
            return dict(sources={path: hashlib.sha256(text.encode()).hexdigest()},
                        suite_sha256=hashlib.sha256(b"charge(7) + bonus(7) == 28").hexdigest(),
                        passed=["both"] if passed else [], failed=[] if passed else ["both"])

        joined = world.preview_edit_sequence("combined.py", program_text.format(3, 5), steps,
                                             checker=combined, together=True)
        if (len(joined["joint"]["tested"]) != 1 or len(joined["joint"]["selected"]) != 2
                or joined["after"] != hashlib.sha256(program_text.format(6, 8).encode()).hexdigest()):
            return False

        # Give two combined previews a phrase, then vary both original
        # amounts. The graph has to recover the step arguments and mode.
        named = world.teach_edit_sequence(joined["request_id"], f"{cue} pair 3 5")
        again = world.preview_edit_sequence("more.py", program_text.format(1, 4), [f"{cue} 1 for 6", f"{cue} 4 for 8"],
                                            checker=combined, together=True)
        taught = world.teach_edit_sequence(again["request_id"], f"{cue} pair 1 4", routine_id=named["routine_id"])
        ask = dict(path="new.py", working=program_text.format(7, 9), instruction=f"{cue} pair 7 9")
        blocked = world.preview_working_edits(**ask)
        if (blocked["pattern"] != "needs_sequence_checks" or blocked["patch"]
                or blocked["candidate_routines"] != [named["routine_id"]]):
            return False
        learned = world.preview_working_edits(**ask, checker=combined)
        if (named["pattern"] != "need_examples" or taught["pattern"] != "supported"
                or not learned.get("utterance_id") or learned.get("method") != "sequence"
                or learned["routine"]["instructions"] != [f"{cue} 7 for 6", f"{cue} 9 for 8"]
                or learned["after"] != joined["after"] or not learned["joint"]["selected"]):
            return False

        # The taught phrase specifies two transformations. On a new
        # program two independent checks need the first one twice.
        def paired_totals(files, base, other):
            names = ((base, "charge"), (base, "bonus"), (other, "surcharge"))
            terms = [code_reading.read_function(world, files[path], name)["term"] for path, name in names]
            a, b, c = [world.inner.evaluate(term, {"n": 7}) for term in terms]
            outcomes = dict(first=a + b == 28, second=c + b == 28)
            return dict(suite_sha256=hashlib.sha256(b"charge and surcharge with bonus").hexdigest(),
                        sources={p: hashlib.sha256(t.encode()).hexdigest() for p, t in files.items()},
                        passed=[k for k in outcomes if outcomes[k]], failed=[k for k in outcomes if not outcomes[k]])

        suffix = "\ndef surcharge(n):\n    return n + {}\n"
        expected = program_text.format(6, 8) + suffix.format(6)
        expanded = world.preview_working_edits("totals.py", program_text.format(7, 9) + suffix.format(7),
                                              instruction=ask["instruction"],
                                              checker=lambda p, t: paired_totals({p: t}, p, p))
        if (expanded["after"] != hashlib.sha256(expected.encode()).hexdigest()
                or len(expanded["joint"]["selected"]) != 3 or len(expanded["joint"]["tested"]) != 4):
            return False

        # Reuse the same instruction and predicates after splitting
        # the first and last function into different source files.
        def modules(a, b):
            return {"charges.py": program_text.format(a, b), "other.py": suffix.format(a)}

        def across(files):
            return paired_totals(files, "charges.py", "other.py")

        multiple = world.preview_working_files(modules(7, 9), instruction=ask["instruction"], check_files=across)
        if (not multiple["patch"] or len(multiple["joint"]["selected"]) != 3
                or {row["path"]: row["after"] for row in multiple["files"]}
                != {p: hashlib.sha256(t.encode()).hexdigest() for p, t in modules(6, 8).items()}):
            return False

        # The second value must exist before the first instruction
        # can use it. Check two predicates of the running program.
        def threshold(path, text):
            term = code_reading.read_function(world, text, "due").get("term")
            value = world.inner.evaluate(term, {"n": 7})
            results = {"lower": value >= 13, "upper": value == 15}
            return dict(suite_sha256=hashlib.sha256(b"due(7)>=13, due(7)==15").hexdigest(),
                        sources={path: hashlib.sha256(text.encode()).hexdigest()},
                        passed=[k for k in results if results[k]], failed=[k for k in results if not results[k]])

        second = f"var{len(world.s.nodes('BindingPractice'))}"
        another = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n", unit="integer",
                                              instruction=f"{second} 1 for 4")
        world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                    lesson_id=another["lesson_ids"][0], instruction=f"{second} 2 for 5")
        stages = [f"{second} 6 for 8", f"{cue} 3 for 6"]
        deferred = world.preview_edit_sequence(path, "def due(n): return n + 3\n", stages,
                                               checker=threshold, reorder=True)
        retry = world.preview_edit_sequence("due.py", "def due(n): return n + 3\n", stages,
                                             checker=threshold, reorder=True)
        if (deferred["order"] != [1, 0] or len(deferred["steps"]) != 3 or retry["order"] != [1, 0]
                or len(retry["steps"]) != 2 or "+def due(n): return n + 8" not in retry["patch"]
                or [cue["sequence_id"] for cue in retry["order_evidence"]] != [deferred["request_id"]]):
            return False

        # Reuse the lesson with no location at all. At n=1 the two
        # changes are indistinguishable. Ask for a useful new label.
        formula = "def fee(n): return n * 3 + 3\n"
        rows = [dict(inputs={"n": 1}, output=9)]
        spec = dict(name="fee", parameters=["n"], examples=rows)
        query = dict(path=path, working=formula, instruction=f"{cue} 3 for 6",
                     observations=dict(sources={path: hashlib.sha256(formula.encode()).hexdigest()}, function=spec))
        first = world.preview_working_edits(**query)
        if first["patch"] or len(first["questions"]) != 1:
            return False
        value = first["questions"][0].get("inputs", {}).get("n")
        if value is None or value == 1:
            return False
        rows.append(dict(inputs={"n": value}, output=value * 3 + 6))
        selected = world.preview_working_edits(**query)
        return (selected["effect"]["status"] == "selected" and "+def fee(n): return n * 3 + 6" in selected["patch"])
    except ValueError:
        return False


def probe_question(world):
    """Give a new label only if the graph asks about a distinguishing input."""
    from domains.function_practice import PracticeError

    name = f"magnitude_{len(world.s.nodes('FunctionPractice'))}"
    site = dict(path="reading.py", working=f"def {name}(n): return 0\n")
    try:
        first = world.learn_function(name, ["n"], [{"inputs": {"n": n}, "output": n} for n in (1, 2, 4)],
                                     **site)
        query = first.get("question")
        if not query or query["inputs"]["n"] >= 0 or first["patch"] or first["reusable"]:
            return False
        revised = world.answer_function(first["request_id"], abs(query["inputs"]["n"]), **site)
    except PracticeError:
        return False
    if not (revised["status"] == "revised" and revised["patch"] and not revised["question"]):
        return False
    return checked_values(world, revised["request_id"], [(-19, 19), (0, 0), (7, 7)])


def probe_coding(world):
    """Read, write and run functions, then transfer an edit across files."""
    from domains import code_reading, code_writing, prog_synthesis

    source = "def area(width, height):\n    return width * height\n"
    written = code_writing.write_read_function(world, source, "area")
    read = (code_reading.read_function(world, written["source"], "area")
            if written.get("ok") else {})
    round_trip = bool(read.get("term")) and all(
        world.inner.evaluate(read["term"], {"width": w, "height": h}) == w * h
        for w, h in ((3, 7), (0, 5), (12, 2)))

    examples = [({"a": a, "b": b}, a + b) for a, b in ((1, 2), (4, 5), (0, 0))]
    attempt = prog_synthesis.synthesize_from_request(
        world.s, world.agent, "write a function combine that yields the sum of a and b",
        examples)
    program = attempt.get("program")
    roots = world.s.neighbours(program, "ir_subgraph") if program is not None else []
    held_out = [(-7, 5), (0, 31), (9, 0)]
    verified = 0
    if len(roots) == 1:
        evaluator = {"type": "ProgEval", "prog": {"type": "Var", "name": "p"},
                     "env": {"type": "Var", "name": "e"}, "oracles": None,
                     "fuel": 10000, "field": ""}
        for a, b in held_out:
            out = world.inner.evaluate(evaluator, {"e": {"a": a, "b": b}, "p": roots[0]})
            if out["halted"] and out["trap"] is None and out["result"] == a + b:
                verified += 1
    transfer = probe_transfer(world)
    answered = probe_edit_answer(world)
    declined = probe_declined_edit(world)
    linked = probe_linked_edit(world)
    keyed = probe_keyed_changes(world)
    contained = probe_contained_edit(world)
    subtree = probe_subtree(world)
    chain = probe_chain(world)
    relocation = probe_relocation(world)
    structure = probe_structure(world)
    scope_answer = probe_scope(world)
    shared_scope = probe_shared_scope(world)
    layout = probe_layout(world)
    frame = probe_frame(world)
    copied_context = probe_context(world)
    extension = probe_extension(world)
    together = probe_two_changes(world)
    members = probe_members(world)
    neighbours = probe_neighbours(world)
    sequence = probe_working_sequence(world)
    label = probe_new_label(world)
    instruction = probe_instruction(world)
    completion = probe_completion(world)
    declaration = probe_declaration(world)
    prerequisite = probe_prerequisite(world)
    condition = probe_condition(world)
    collection = probe_collection(world)
    records = probe_records(world)
    function_tests = probe_function_tests(world)
    function_group = probe_function_group(world)
    function = probe_function(world)
    calculation = probe_calculation(world)
    checked_edit = probe_checked_edit(world)
    clarification = probe_question(world)
    one_example = probe_one_example(world)
    rows = probe_corresponding_rows(world)
    return {"one_example": one_example, "corresponding_rows": rows, "declined_edit": declined,
            "function_transfer": function, "computed_edit": calculation, "probe": "coding", "area_round_trip": round_trip,
            "edit_transfer": transfer, "edit_answer": answered, "linked_edit": linked, "checked_edit": checked_edit,
            "keyed_edits": keyed, "contained_edit": contained, "subtree": subtree, "chain": chain,
            "relocation": relocation,
            "clarification": clarification,
            "inferred_structure": structure, "scope_answer": scope_answer, "shared_scope": shared_scope,
            "inferred_frame": frame, "layout": layout, "members": members, "paired_changes": together, "extension": extension,
            "copied_context": copied_context, "neighbours": neighbours, "working_sequence": sequence,
            "inferred_label": label, "condition": condition, "collection": collection, "records": records,
            "function_tests": function_tests, "function_group": function_group,
            "learned_instruction": instruction, "completed_instruction": completion,
            "declaration": declaration, "prerequisite": prerequisite,
            "synthesis": attempt.get("status"), "construction": attempt.get("construction"),
            "examples": len(examples), "held_out": len(held_out), "verified": verified,
            "passed": round_trip and transfer and answered and declined and linked and keyed and contained and subtree
            and chain and relocation and copied_context and members and together and extension and neighbours
            and one_example and rows and completion
            and sequence and label and instruction and declaration and prerequisite and condition and collection and records
            and function_tests and function_group and function
            and calculation and clarification and checked_edit and structure and scope_answer and shared_scope and frame and layout
            and attempt.get("status") == "accepted" and verified == len(held_out)}


def probe(world, profile, details):
    from substrate.seed_installation import rule_slot_owners
    inner = world.inner
    inner.reset_rule_costs()
    if profile in CODING:
        outcome = probe_coding(world)
    elif profile in ("core", "cognition"):
        node = inner.add_node("GoalRequest", {"label": "compare samples", "priority": 2.0})
        inner.add_edge_unchecked(world.agent, "goal_request", node)
        steps = inner.run_rules(max_steps=1000)
        matches = [goal for goal in inner.neighbours(world.agent, "has_goal")
                   if inner.node(goal)["attrs"].get("label") == "compare samples"]
        effect = (len(matches) == 1 and inner.node(matches[0])["attrs"].get("priority") == 2.0
                  and not inner.has_edge(world.agent, "goal_request", node))
        outcome = {"probe": "one_goal_request", "goal_created_and_request_consumed": effect,
                   "steps": steps, "step_limit": 1000, "passed": effect and steps < 1000}
    else:
        from substrate.boot_profiles import prepass_conversation_turn
        signal = "Hello."
        if profile in CONVERSATION:
            prepass_conversation_turn(world, signal)
        reply = world.converse(signal)
        receipts = [world.s.node(n)["attrs"] for n in world.s.nodes("ProductionGateReceipt")]
        released = [r for r in receipts if r.get("status") == "released"
                    and r.get("surface") == reply and r.get("semantic_event") == "greeting"]
        outcome = {"probe": "greeting", "released": len(released),
                   "reply": reply, "passed": bool(reply) and len(released) == 1}
    costs = inner.rule_costs()
    owners = rule_slot_owners(world.s, costs)
    return {**outcome, **activity(costs, owners, details, rules=inner.export_rules())}


def measure(profile, details=None):
    from substrate.boot_core import CORE_SEEDS, load_seeds_into
    from substrate.boot_profiles import (
        CHAT_SEEDS, COGNITION_ON_SEEDS, boot_cognition_on,
    )
    from substrate.world_adapter import WorldAdapter

    if profile == "chat":
        from scripts import jabberwock_daemon as daemon
        with tempfile.TemporaryDirectory() as directory:
            world, _ = daemon.boot(Path(directory), "chat", strict_profile=True)
    elif profile == "cognition":
        world = boot_cognition_on()
    elif profile in ("core", "extended_conversation", "after_readers"):
        world = WorldAdapter()
    else:
        world = WorldAdapter(seeds=())
    with contextlib.closing(world):
        result = {}
        if profile == "after_readers":
            from domains.reflective_faculty import _ensure_shape_decode_loop
            from substrate.seed_installation import rule_slot_owners
            result["reader_boots"] = []
            for label, load in (
                    ("comprehension", world._ensure_comprehension_seeds),
                    ("shape_decode", lambda: _ensure_shape_decode_loop(
                        world.s, world.inner, world.agent))):
                load()
                names = world.inner.rule_names()
                attributed = len(rule_slot_owners(world.s, names))
                result["reader_boots"].append({
                    "stage": label, "rule_slots": len(names), "attributed": attributed,
                    "passed": len(set(names)) == len(names) == attributed,
                })
        if profile == "chat":
            selected = manifest_closure(CORE_SEEDS + CHAT_SEEDS) | {"cognitive_scheduler"}
            first = installation(world, selected)
            with tempfile.TemporaryDirectory() as directory:
                daemon.checkpoint(world, Path(directory), keep=2)
                restored, source = daemon.boot(Path(directory), "chat", strict_profile=True)
                with contextlib.closing(restored):
                    result["restored_and_reused"] = (
                        source == "checkpoint" and first == installation(restored, selected))
        elif profile in ("core", "cognition"):
            requested = CORE_SEEDS + (COGNITION_ON_SEEDS if profile == "cognition" else ())
            selected = manifest_closure(requested)
            first = installation(world, selected)
            load_seeds_into(world.s, world.agent, requested)
            result["repeat_identical"] = first == installation(world, selected)
        else:
            if profile == "after_coding_readers":
                coding_readers(world)
            report = load_selection(world, profile)
            selection = report.get("selection", {})
            selected = set(selection.get("selected_seed_ids", report.get("order", ())))
            result["loader"] = loader_summary(report, ROOT / "seeds")
            if profile in CONVERSATION:
                result["local_resources"] = {
                    "wordnet_index": report.get("wordnet_index_ready"),
                    "situation": report.get("situation_resources"),
                }
        installed = installation(world, selected, details)
        result["boot"] = installed
        if "loader" in result:
            result["repeat"] = repeat_load(world, profile, selected, installed)
        if profile != "bulk":
            result["activity"] = probe(world, profile, details)
        if profile == "core":
            with tempfile.TemporaryDirectory() as directory:
                snapshot = Path(directory) / "world.json"
                world.save(snapshot)
                with contextlib.closing(WorldAdapter.load(snapshot)) as restored:
                    before = installation(restored, selected)
                    load_seeds_into(restored.s, restored.agent, CORE_SEEDS)
                    result["restored_and_reused"] = (
                        before == installation(world, selected) == installation(restored, selected))
        result["failures"] = failures(result)
        result["passed"] = not result["failures"]
        return result


def run(profiles, details_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    report = {"schema": "ocelot.utilisation.measurement.v1", "commit": git("rev-parse", "HEAD"),
              "tracked_changes": bool(git("status", "--porcelain", "--untracked-files=no")),
              "python": sys.version.split()[0], "related_tests": list(TESTS), "profiles": {}}
    details = {}
    with tempfile.TemporaryDirectory(prefix="ocelot-measure-") as directory:
        for profile in profiles:
            home = Path(directory) / profile
            home.mkdir()
            env = dict(os.environ, HOME=str(home), TMPDIR=str(home),
                       XDG_STATE_HOME=str(home / "state"), XDG_CACHE_HOME=str(home / "cache"),
                       XDG_CONFIG_HOME=str(home / "config"), OZMA_NO_LLM="1",
                       OZMA_SEED_PERSIST_DISABLED="1", PYTHONHASHSEED="0")
            env.setdefault("NLTK_DATA", str(Path.home() / "nltk_data"))
            env.setdefault("PYTHONUSERBASE", site.getuserbase())
            dest = home / "result.json"
            command = [sys.executable, str(Path(__file__).resolve()), "--worker", profile, str(dest)]
            if details_path:
                command.append("--capture-slots")
            subprocess.run(command, cwd=ROOT, env=env, check=True, stdout=sys.stderr)
            data = json.loads(dest.read_text())
            if report.setdefault("engine", data["engine"]) != data["engine"]:
                raise RuntimeError("Profile workers used different engines")
            report["profiles"][profile] = data["result"]
            details[profile] = data["details"]
    rows = report["profiles"]
    for name, family in (("conversation", CONVERSATION), ("coding", CODING)):
        compared = [rows[p]["boot"] for p in family if p in rows]
        if len(compared) > 1:
            keys = ("manifest_set_sha256", "rule_names_sha256", "nodes", "edges")
            report[f"{name}_installations_agree"] = all(
                boot[k] == compared[0][k] for k in keys for boot in compared[1:])
    if details_path:
        details_path.write_text(json.dumps(details, indent=2, sort_keys=True) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=PROFILES)
    parser.add_argument("--details", type=Path, help="Write provider records and individual rule counts")
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--capture-slots", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        profile, path = args.worker
        if profile not in PROFILES:
            parser.error("unknown profile")
        sys.path.insert(0, str(ROOT))
        identity = native_identity()
        details = {} if args.capture_slots else None
        result = measure(profile, details)
        Path(path).write_text(json.dumps(dict(engine=identity, result=result, details=details)))
        return 0
    report = run(args.profiles, args.details)
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(not (all(r["passed"] for r in report["profiles"].values())
                    and report.get("conversation_installations_agree", True)
                    and report.get("coding_installations_agree", True)))


if __name__ == "__main__":
    sys.exit(main())
