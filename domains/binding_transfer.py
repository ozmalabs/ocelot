"""Typed observations in, BindingRequest nodes out. Decisions live in the seed."""
from __future__ import annotations

import json

from substrate.boot_core import ensure_native_seeds

SEED = "binding_transfer"

# Measure every word alike before ingest. A paused or rejected request
# should never need to store the surrounding documents for this check.
_COUNTS = {"type": "MapList", "source": {"type": "Var", "name": "words"}, "var_name": "word",
           "value": {"type": "StrCount", "text": {"type": "Var", "name": "text"},
                     "sub": {"type": "Var", "name": "word"}}}


def word_counts(world, material, words):
    if not words or not isinstance(material, str) or len(material.encode()) > 5 * 1024 * 1024:
        raise ValueError("supply bounded source material with one instruction")
    return world.inner.evaluate(_COUNTS, {"text": material, "words": words})


def _fields(row):
    """One ordered record of (kind, scalar) pairs. No reserved strings."""
    fields = [(kind, value) for kind, value in row]
    if not fields or any(not isinstance(kind, str) or not kind
                         or type(value) not in (str, int) for kind, value in fields):
        raise ValueError("expected nonempty field names and string or integer values")
    return fields


def _instructed(world, lesson):
    if not world.inner.has_edge(world.agent, "practises_binding", lesson):
        raise ValueError("unknown practice for this agent")
    return bool(world.s.node(lesson)["attrs"].get("instructed"))


def _add(world, parent, edge, kind, **attrs):
    if edge in {"binding_example", "binding_keep", "binding_request"} and not world.inner.has_edge(
            world.agent, "practises_binding", parent):
        raise ValueError("unknown practice for this agent")
    node = world.s.add_node(kind, {"owner": world.agent, **attrs})
    world.s.add_edge(parent, edge, node)
    return node


def compare_ranges(world, before, after, *, original, revised, instruction=None, separate=False,
                   within=False, structures=False, scope_revision=None, scope_answer=None, steps=1024):
    """Show the graph two sequences and the named, ordered spans in each."""
    before, after = _fields(before), _fields(after)

    def ranges(catalog, fields):
        result = {}
        for name, spans in catalog.items():
            if not isinstance(name, str) or not name:
                raise ValueError("each view needs a name")
            items = result[name] = []
            end = 0
            for start, stop in spans:
                if type(start) is not int or type(stop) is not int or not end <= start < stop <= len(fields):
                    raise ValueError("supply disjoint ranges within each view in field order")
                items.append((start, stop))
                end = stop
        return result

    old, new = ranges(original, before), ranges(revised, after)
    previous = choice = None
    if scope_answer is not None:
        from substrate_rs import NodeID

        if (not isinstance(scope_answer, (tuple, list)) or len(scope_answer) != 2
                or type(scope_answer[0]) is not int or not 0 <= scope_answer[0] < 2**32
                or scope_answer[1] not in ("yes", "no")):
            raise ValueError("a scope answer needs the original request ID and yes or no")
        previous, choice = NodeID(scope_answer[0]), scope_answer[1]
        if (previous not in world.s.nodes("BindingView")
                or not world.inner.has_edge(world.agent, "compares_ranges", previous)):
            raise ValueError("unknown scope request for this agent")
    ensure_native_seeds(world.s, world.agent, (SEED,))
    node = _add(world, world.agent, "compares_ranges", "BindingView",
                before=before, after=after, original=old, revised=new, separate=separate, within=within,
                structures=structures, scope_revision=scope_revision, scope_choice=choice,
                instruction=instruction_words(instruction) if instruction is not None else None)
    if previous is not None:
        world.s.add_edge(node, "answers_scope", previous)
    world.s.tick(max_steps=steps)
    return node


def compare_declarations(world, name, canonical, original, revised, *, snapshot, instruction, steps=1024):
    """Report the requested name and the two syntax inventories to the graph."""
    ensure_native_seeds(world.s, world.agent, (SEED,))
    node = _add(world, world.agent, "compares_ranges", "BindingView",
                declaration=name, canonical=canonical, original=original, revised=revised, snapshot=snapshot,
                instruction=instruction)
    world.s.tick(max_steps=steps)
    return node


def _row_data(rows):
    def layout(value, depth=0):
        if isinstance(value, str) or type(value) is int:
            return value
        if depth < 4 and isinstance(value, (list, tuple)):
            return tuple(layout(child, depth + 1) for child in value)
        raise ValueError("expected a row form made of strings, integers and tuples")

    if not isinstance(rows, (list, tuple)) or len(rows) > 8192:
        raise ValueError("expected at most 8192 rows")
    result = []
    for form, fields in rows:
        if not isinstance(fields, (list, tuple)):
            raise ValueError("expected a sequence of row fields")
        result.append((layout(form), _fields(fields) if fields else []))
    return result


def _row_decision(world, request, steps):
    world.s.tick(max_steps=steps)
    if world.s.node(request)["attrs"].get("decision") is None:
        raise ValueError("the graph did not finish comparing the rows")
    return request


def compare_rows(world, original, working, *, snapshot, steps=1024):
    """Present ordered (form, fields) observations. The graph finds any correspondence."""
    if not snapshot:
        raise ValueError("supply a working snapshot for the row comparison")
    before, after = _row_data(original), _row_data(working)
    ensure_native_seeds(world.s, world.agent, (SEED,))
    request = _add(world, world.agent, "compares_rows", "BindingRows",
                   original=before, working=after, snapshot=snapshot)
    return _row_decision(world, request, steps)


def row_request(world, request_id):
    from substrate_rs import NodeID

    if type(request_id) is int and 0 <= request_id < 2**32:
        node = NodeID(request_id)
        if (world.inner.has_edge(world.agent, "compares_rows", node)
                and world.s.node(node)["attrs"].get("owner") == world.agent):
            return node
    return None


def answer_rows(world, request_id, answer, *, snapshot, steps=1024):
    """Give the graph an answer and the current snapshot."""
    earlier = row_request(world, request_id)
    if earlier is None:
        raise ValueError("unknown row comparison for this agent")
    if answer not in ("use", "keep"):
        raise ValueError("answer a row question with use or keep")
    ensure_native_seeds(world.s, world.agent, (SEED,))
    request = _add(world, world.agent, "compares_rows", "BindingRows", answer=answer, snapshot=snapshot)
    world.s.add_edge(request, "answers_rows", earlier)
    return _row_decision(world, request, steps)


def instruction_words(text):
    """Preserve spelling and order. The graph learns the roles of the words."""
    if not isinstance(text, str) or not text.isprintable() or len(text.encode()) > 1024:
        raise ValueError("supply a single printable instruction up to 1024 bytes")
    words = text.split()
    if not 1 <= len(words) <= 64:
        raise ValueError("supply 1 to 64 words per instruction")
    return [("word", word) for word in words]


def interpret(world, instruction, *, checker=False, steps=1024):
    """Ask which saved practices cover a new utterance."""
    words = instruction_words(instruction)
    ensure_native_seeds(world.s, world.agent, (SEED,))
    node = _add(world, world.agent, "issues_instruction", "BindingUtterance", status="pending",
                instruction=words, checker=checker)
    world.s.tick(max_steps=steps)
    return node


def compose(world, initial, offer, *, steps=1024):
    """Present an explicit way to meet the need reported by one request."""
    words = instruction_words(offer)
    ensure_native_seeds(world.s, world.agent, (SEED,))
    plan = _add(world, world.agent, "plans_binding", "BindingPlan", initial=initial, offer=words, pending=True)
    world.s.tick(max_steps=steps)
    return plan


def report_step(world, plan, request, version, *, steps=1024):
    """Return a requested observation and the version it produced."""
    if not world.inner.has_edge(world.agent, "plans_binding", plan):
        raise ValueError("unknown plan for this agent")
    attrs = world.s.node(plan)["attrs"]
    event = (attrs.get("decision") or {}).get("status")
    if event not in ("supply", "retry") or attrs["pending"]:
        raise ValueError("the plan has no outstanding request")
    if not isinstance(version, str) or not version:
        raise ValueError("expected a version for the observed result")
    world.s.set_attr(plan, event, request)
    world.s.set_attr(plan, "intermediate" if event == "supply" else "result", version)
    world.s.set_attr(plan, "pending", True)
    world.s.tick(max_steps=steps)


def practice(world, label="", *, unit=None, linked=False, instructed=False):
    """Name a record unit when copied fields represent whole values."""
    if unit is not None and (not isinstance(unit, str) or not unit):
        raise ValueError("expected a nonempty unit name")
    ensure_native_seeds(world.s, world.agent, (SEED,))
    if type(instructed) is not bool or (linked and instructed):
        raise ValueError("use instructions with ordinary records")
    return _add(world, world.agent, "practises_binding", "BindingPractice", label=label, unit=unit, linked=linked,
                instructed=instructed)


def _named(value):
    return (isinstance(value, tuple) and len(value) == 2
            and all(isinstance(item, str) and item for item in value))


def _subject(value):
    if value is not None and not _named(value):
        raise ValueError("supply the kind and name of the enclosing record")
    return value


def _context(names, *, named=True):
    """Order roles from inside out. A named role pairs its kind and identity."""
    if isinstance(names, str):
        raise ValueError("expected a sequence of role names")
    roles = tuple(names)
    for name in roles:
        if isinstance(name, str) and name:
            continue
        if named and _named(name):
            continue
        raise ValueError("expected nonempty role names")
    return roles


def _groups(groups, fields):
    spans = []
    for start, end, label in groups:
        if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(fields)
                or not ((isinstance(label, str) and label) or _named(label))):
            raise ValueError("supply named half-open field ranges inside the observation")
        spans.append((start, end, label))
    return tuple(spans)


def _members(item, fields):
    if item is None:
        return None
    if not isinstance(item, dict) or item.keys() != {"owner", "keys", "ranges", "names"}:
        raise ValueError("expected ordered member labels and ranges")
    owner, names, spans = item["owner"], item["keys"], item["ranges"]
    if (not isinstance(owner, (tuple, list)) or not owner or not all(isinstance(s, str) for s in owner)
            or not isinstance(names, (tuple, list)) or not isinstance(spans, (tuple, list))):
        raise ValueError("expected a named owner and ordered labels")
    if not isinstance(item["names"], (tuple, list)):
        raise ValueError("expected identifier readings for each member")
    end = 0
    for name, span, terms in zip(names, spans, item["names"], strict=True):
        if (not isinstance(terms, (tuple, list)) or not all(isinstance(s, str) and s for s in terms)
                or not isinstance(span, (tuple, list)) or len(span) != 2):
            raise ValueError("expected a range and identifier readings for each member")
        a, b = span
        if not isinstance(name, str) or type(a) is not int or type(b) is not int or not end <= a < b <= len(fields):
            raise ValueError("expected disjoint member ranges within each record")
        end = b
    return item


def _change(pair):
    if pair is None:
        return None
    before, after = pair
    return _fields(before), _fields(after)


def observe(world, lesson, before, after, *, site="", context=(), source="", groups=(), result_groups=(),
            reserved=(), follow=None, follow_site="", isolate=False, instruction=None,
            subject=None, result_subject=None, result_reserved=None, separators=(), value_kinds=None, members=None,
            spellings=None, field_names=(), field_shape=None, declarations=(), scopes=(), routes=(),
            compiler_scope=None):
    """Supply one pair. A named source can provide several distinct sites."""
    if type(isolate) is not bool or (isolate and follow is not None):
        raise ValueError("isolate a sequence in one unpaired observation")
    if not all(isinstance(s, str) for s in (site, source, follow_site)):
        raise ValueError("expected a site and source name")
    before, after = _fields(before), _fields(after)
    words = None if instruction is None else instruction_words(instruction)
    if (bool(words) != _instructed(world, lesson)
            or (words and follow is not None)):
        raise ValueError("supply an instruction for each example in an instructed practice only")
    effects = {}
    if words and compiler_scope:
        effects["compiler_scope"] = compiler_scope
    if words and routes and any(routes):
        effects["body_routes"] = routes
    if words and scopes and any(scopes):
        effects["child_scopes"] = scopes
    if declarations and any(declarations):
        effects["declarations"] = tuple(_context(path) for path in declarations)
    if field_shape is not None:
        effects["field_shape"] = field_shape
    if field_names:
        readings = []
        for index, terms in field_names:
            if type(index) is not int or not 0 <= index < len(after) or (readings and index <= readings[-1][0]):
                raise ValueError("expected ordered positions in the result")
            readings.append((index, _context(terms, named=False)))
        effects["field_names"] = tuple(readings)
    if spellings is not None:
        if not isinstance(spellings, dict) or not all(isinstance(x, str) and isinstance(y, str)
                                                      for x, y in spellings.items()):
            raise ValueError("expected a map of identifier spellings")
        if spellings:
            effects["spellings"] = spellings
    if members is not None:
        original, updated = members
        if original is not None or updated is not None:
            effects["members"] = (_members(original, before), _members(updated, after))
    if separators:
        effects.update(separators=separators, value_kinds=value_kinds)
    if words:
        effects.update(subject=_subject(subject), result_subject=_subject(result_subject),
                       result_reserved=None if result_reserved is None else frozenset(
                           _context(result_reserved, named=False)))
    return _add(world, lesson, "binding_example", "BindingExample", instruction=words, **effects,
                before=before, after=after, site=site, source=source, context=_context(context), isolate=isolate,
                groups=_groups(groups, before), result_groups=_groups(result_groups, after),
                reserved=frozenset(_context(reserved, named=False)), follow=_change(follow), follow_site=follow_site)


def withdraw(world, lesson, example):
    """Detach an observation. Preserve the original observation and past requests."""
    return world.s.remove_edge(lesson, "binding_example", example)


def keep(world, lesson, before, *, site="", context=()):
    """Supply a counterexample, including the context in which it must remain unchanged."""
    if not isinstance(site, str):
        raise ValueError("expected a site name")
    return _add(world, lesson, "binding_keep", "BindingExclusion",
                before=_fields(before), site=site, context=_context(context))


def unkeep(world, lesson, observation):
    return world.s.remove_edge(lesson, "binding_keep", observation)


def _runs(runs, size, site_index):
    """Translate bounded, ordered readings. Preserve JSON type and missing values."""
    def scalar(value):
        if ((value is not None and type(value) not in (bool, str, int))
                or (type(value) is int and abs(value) >= 2**63)
                or (isinstance(value, str) and len(value.encode()) > 256)):
            raise ValueError("expected null, boolean, bounded integer or short text reading")
        return json.dumps(value, ensure_ascii=True)

    if not isinstance(runs, list) or not 1 <= len(runs) <= 32:
        raise ValueError("supply one to 32 observed runs")
    encoded, names = [], set()
    for run in runs:
        if not isinstance(run, dict) or set(run) != {"name", "steps"}:
            raise ValueError("each run needs a name and steps")
        name, steps = run["name"], run["steps"]
        if (not isinstance(name, str) or not name.strip() or not name.isprintable()
                or len(name) > 128 or name in names):
            raise ValueError("each run needs a distinct short printable name")
        names.add(name)
        if not isinstance(steps, list) or not 1 <= len(steps) <= 64:
            raise ValueError("supply one to 64 steps for each run")
        points = []
        for item in steps:
            if not isinstance(item, dict) or set(item) not in ({"site"}, {"site", "expected", "actual"}):
                raise ValueError("supply a site with both readings or neither")
            index = item["site"] if site_index is None else site_index(item["site"])
            if type(index) is not int or not 0 <= index < size:
                raise ValueError("a step must identify an input record")
            point = dict(index=index)
            if "actual" in item:
                point.update(actual=scalar(item["actual"]), expected=scalar(item["expected"]))
            points.append(point)
        if "actual" not in points[-1]:
            raise ValueError("the last step needs observed and expected values")
        encoded.append(dict(name=name, steps=points))
    return encoded


def request(world, lesson, cases, *, contexts=None, groups=None, document=None, introduced=(),
            reserved=None, trigger=None, changes=None, unit=None, within=False, answer_to=None, choice=None, omit=(),
            instruction=None, subjects=None, readback=None, material=None, runs=None, site_index=None,
            experiment=None, steps=1024):
    """Send fresh cases and return the request ID, including on budget exhaustion."""
    rows = [_fields(case) for case in cases]
    if document is not None and "members" in document:
        for item, fields in zip(document["members"], rows, strict=True):
            _members(item, fields)
    roles = [()] * len(rows) if contexts is None else [_context(c) for c in contexts]
    if len(rows) != len(roles):
        raise ValueError("supply one context per case")
    spans = [()] * len(rows) if groups is None else [
        _groups(parts, row) for parts, row in zip(groups, rows, strict=True)]

    # Repeated lexical environments share one set in the input.
    catalog = {}
    indexes = []
    if reserved is not None:
        for names, _ in zip(reserved, rows, strict=True):
            indexes.append(catalog.setdefault(frozenset(_context(names, named=False)), len(catalog)))
    introductions = list(introduced)
    group = (isinstance(choice, str) and choice.startswith("group-") and len(choice) <= 9
             and choice[6:].isascii() and choice[6:].isdigit())
    if answer_to is not None or choice is not None:
        if (answer_to is None or (not group and choice not in ("carry", "fixed", "use", "keep")) or introductions
                or isinstance(lesson, (list, tuple))):
            raise ValueError("answer one question with carry, fixed, use, keep or a displayed group")
        if answer_to not in world.s.nodes("BindingRequest"):
            raise ValueError("unknown binding request for this agent")

    if within and (lesson is None or isinstance(lesson, (list, tuple)) or trigger is not None or introductions):
        raise ValueError("match inside a record using one saved lesson")
    words = None if instruction is None else instruction_words(instruction)
    if words and (lesson is None or isinstance(lesson, (list, tuple)) or changes or trigger
                  or not _instructed(world, lesson)):
        raise ValueError("use an instruction with one instructed practice")
    if answer_to is not None and words:
        question = world.s.node(answer_to)["attrs"].get("question") or {}
        if not question.get("described") or words != question["instruction"]:
            raise ValueError("answer the original instruction")
    shared = dict(cases=rows, contexts=roles, groups=spans, document=document, reservations=list(catalog),
                  instruction=words,
                  environments=indexes, trigger=_change(trigger))
    if omit:
        if (answer_to is None or not group or len(omit) > 64
                or any(type(i) is not int or not 0 <= i < len(rows) for i in omit)):
            raise ValueError("omit only positions in a displayed group")
        if not (world.s.node(answer_to)["attrs"].get("question") or {}).get("can_omit"):
            raise ValueError("this saved question does not support omitting sites. Review a group in a fresh session")
        shared["omit"] = list(omit)
    if runs is not None or experiment is not None:
        measured = experiment is not None and "original" in experiment
        if ((not words and not measured) or introductions or (document and "targets" in document)
                or (answer_to is not None and (not measured or choice != "use" or "sequence" in experiment))):
            raise ValueError("use observations with an instruction on untargeted records")
        if experiment is not None:
            if runs is not None:
                raise ValueError("supply either readings or a function, not both")
            shared.update(testing=True)
        else:
            shared.update(traced=True, runs=_runs(runs, len(rows), site_index))
    if material is not None:
        shared["counts"] = word_counts(world, material, [w for _, w in words or ()])
    if readback is not None:
        if not words or answer_to is None or choice != "use":
            raise ValueError("supply the resulting record only when approving an instructed example")
        fields = _fields(readback["fields"])
        shared["readback"] = dict(fields=fields, groups=_groups(readback["groups"], fields),
                                  reserved=frozenset(_context(readback["reserved"], named=False)),
                                  subject=_subject(readback["subject"]))
    if subjects is not None:
        shared["subjects"] = [_subject(s) for _, s in zip(rows, subjects, strict=True)]

    def submit(owner):
        status = "pending" if answer_to is None else "answering"
        node = _add(world, owner, "binding_request", "BindingRequest", status=status, choice=choice,
                    lesson=owner, introduced=introductions, within=within, **shared)
        if experiment is not None:
            _add(world, node, "checks_effect", "BindingExperiment", **experiment)
        if answer_to is not None:
            world.s.add_edge(node, "answers_binding", answer_to)
        return node

    if changes is not None:
        if (lesson is not None or trigger is not None or introductions or answer_to is not None
                or (document is not None and "targets" in document)):
            raise ValueError("supply changes without lessons, target sites or answers")
        changes = [_change(pair) for pair in changes]
        if not 1 <= len(changes) <= 16 or any(pair is None for pair in changes):
            raise ValueError("supply one to sixteen changes with keys")
    if lesson is None:
        if (trigger is None and changes is None) or introductions or answer_to is not None:
            raise ValueError("supply a new change to recall linked practices")
        if unit is not None and (not isinstance(unit, str) or not unit):
            raise ValueError("expected a nonempty unit name")
        ensure_native_seeds(world.s, world.agent, (SEED,))
        if changes is None:
            node = _add(world, world.agent, "reviews_bindings", "BindingReview",
                        status="recalling", unit=unit, method="linked", **shared)
        else:
            node = _add(world, world.agent, "submits_changes", "BindingBatch", status="pending",
                        unit=unit, method="keyed", changes=changes, **shared)
    elif isinstance(lesson, (list, tuple)):
        if not 2 <= len(lesson) <= 16 or len(set(lesson)) != len(lesson):
            raise ValueError("supply two to sixteen distinct practices for a review")
        if any(not world.inner.has_edge(world.agent, "practises_binding", item) for item in lesson):
            raise ValueError("unknown practice for this agent")
        unit = world.s.node(lesson[0])["attrs"].get("unit")
        node = _add(world, world.agent, "reviews_bindings", "BindingReview", status="pending",
                    size=len(lesson), method="agreement", unit=unit, document=document)
        for item in lesson:
            world.s.add_edge(node, "considers_binding", submit(item))
    else:
        node = submit(lesson)
    world.s.tick(max_steps=steps)
    return node


def _sources(items):
    return [dict(path=path, sha256=value) for path, value in sorted(items)]


def rendered(world, request, versions, patch_sha256, *, review=False):
    """Supply the renderer's file observations and return the graph's decision."""
    world.s.set_attr(request, "rendered", {
        "before": _sources((r["path"], r["before"]) for r in versions),
        "after": _sources((r["path"], r["after"]) for r in versions),
        "patch_sha256": patch_sha256,
    })
    world.s.tick(max_steps=1024)
    attrs = world.s.node(request)["attrs"]
    if not attrs.get("reviewed" if review else "receipt"):
        raise ValueError("the graph did not confirm the rendered edit")
    return attrs


def refutations(reply):
    return [dict(comparison_id=r["comparison"].value, **r["result"]) for r in reply.get("refutations", ())]


def _checks(report, *, limit=16):
    """Decode one bounded set of named observations in stable order."""
    def digest(value):
        return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)

    if not isinstance(report, dict) or set(report) != {"suite_sha256", "sources", "passed", "failed"}:
        raise ValueError("supply the suite digest, sources, passed and failed checks")
    files = report["sources"]
    if (not digest(report["suite_sha256"]) or not isinstance(files, dict) or not 1 <= len(files) <= limit
            or any(not isinstance(k, str) or not 1 <= len(k) <= 512 or not digest(v) for k, v in files.items())):
        raise ValueError("supply digests for the suite and each source file")
    passed, failed = report["passed"], report["failed"]
    if not isinstance(passed, list) or not isinstance(failed, list) or not 1 <= len(passed) + len(failed) <= 4096:
        raise ValueError("supply one to 4096 named checks")
    names = passed + failed
    if (any(not isinstance(n, str) or not n.strip() or not n.isprintable() or len(n.encode()) > 1024 for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("supply distinct printable check names")
    return dict(suite_sha256=report["suite_sha256"], sources=_sources(files.items()),
                passed=sorted(passed), failed=sorted(failed))


def record_checks(world, request, parent, candidate):
    """Submit two reported runs. Only the seed can create a comparison."""
    return _record_outcomes(world, request, _checks(parent), _checks(candidate))


def _record_outcomes(world, request, parent, candidate):
    """Submit outcomes already decoded at the file or observation boundary."""
    attrs = world.s.node(request)["attrs"]
    if attrs.get("owner") != world.agent or not attrs.get("receipt"):
        raise ValueError("this request has no recorded preview for this agent")
    world.s.set_attr(request, "reported", dict(parent=parent, candidate=candidate))
    try:
        world.s.tick(max_steps=1024)
        outcome = world.s.node(request)["attrs"].get("comparison")
        if outcome is None:
            raise ValueError("checks must match the preview, suite, check names and original runs")
        result = world.s.node(outcome)["attrs"]
        metadata = {}
        if result.get("approved_question") is not None:
            metadata["approved_question"] = result["approved_question"].value
        return dict(comparison_id=outcome.value, source=result["source"],
                    patch_sha256=result["rendered"]["patch_sha256"], **metadata, **result["result"])
    finally:
        for key in ("reported", "assessment", "comparison"):
            world.s.set_attr(request, key, None)
