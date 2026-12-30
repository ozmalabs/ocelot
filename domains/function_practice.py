"""Integer examples into the graph, function drafts out. No code execution."""
from __future__ import annotations

import json
import keyword
import re

from domains import function_site
from substrate.boot_core import load_seeds_into
from substrate_rs import NodeID

SEED = "function_practice"


class PracticeError(ValueError):
    """A processing phase was unavailable in this world."""


def _identifier(name, *, function=False):
    pattern = r"_?[a-z][a-z0-9_]*" if function else r"[a-z][a-z0-9_]*"
    if (not isinstance(name, str) or not re.fullmatch(pattern, name)
            or keyword.iskeyword(name) or name in {"min", "max", "sum"}):
        raise ValueError("use lowercase Python identifiers other than min, max and sum")


def _output(value, predicate):
    if predicate:
        if type(value) is not bool:
            raise ValueError("supply a boolean answer for a predicate")
    elif type(value) is not int or abs(value) >= 2**31:
        raise ValueError("supply an integer answer of magnitude below 2**31")


def _observations(parameters, examples, predicate):
    if not isinstance(examples, (tuple, list)):
        raise ValueError("supply a sequence of examples")
    rows = list(examples)
    if not 1 <= len(rows) <= 128:
        raise ValueError("supply 1 to 128 examples per observation")
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"inputs", "output"}
                or not isinstance(row["inputs"], dict) or set(row["inputs"]) != set(parameters)):
            raise ValueError("supply named inputs for every parameter and one output")
        if any(type(x) is not int or abs(x) >= 2**31 for x in row["inputs"].values()):
            raise ValueError("supply integer inputs with magnitude below 2**31")
        _output(row["output"], predicate)
    return rows


def _probes(parameters, probes):
    """Translate permitted question inputs. Never attach an expected value."""
    if probes is None:
        return None
    if not isinstance(probes, (tuple, list)) or not 1 <= len(probes) <= 128:
        raise ValueError("supply 1 to 128 unlabelled probes")
    for candidate in probes:
        if (not isinstance(candidate, dict) or set(candidate) != set(parameters)
                or any(type(v) is not int or abs(v) >= 2**31 for v in candidate.values())):
            raise ValueError("supply named integer inputs for each probe")
    if len({tuple(row[k] for k in parameters) for row in probes}) != len(probes):
        raise ValueError("supply distinct probe inputs")
    return list(probes)


def _translate(source, name, *, collection=False):
    """Read syntax on a temporary native graph. Only the expression leaves this reader."""
    from substrate_rs import Substrate
    from domains import ast_to_term

    if not source:
        return {}
    syntax = Substrate()
    ast_to_term.open_ast_productions(syntax)
    try:
        parsed = ast_to_term.ingest_ast(syntax, source, root_label="function_practice")
        records = {}
        if isinstance(collection, dict) and "record" in collection:
            records[collection["record"]] = dict(collection["fields"])
        emitter = ast_to_term.AstTermEmitter(syntax, held_leaves={}, module_root=parsed["root"],
                                            integer_extrema=True, ordered_collections=bool(collection),
                                            record_fields=records)
        tree = emitter.emit_function(parsed["func_roots"][name])
        # Bound the expanded I/O payload before copying any repeated
        # subtrees. One compact helper call can expand many times.
        encoder = json.JSONEncoder(sort_keys=True, separators=(",", ":"))
        remaining, parts = 64 * 1024, []
        for block in encoder.iterencode(tree):
            remaining -= len(block)
            if remaining < 0:
                return {"read_error": "expanded integer expression exceeds 64 KiB"}
            parts.append(block)
    except (KeyError, ast_to_term.EmitError, SyntaxError, RecursionError) as exc:
        return {"read_error": str(exc)}
    return {"read_source": source, "expanded": "".join(parts)}


def _readback(world, source, name, parameters, *, collection=False, retain=True):
    """Translate source to a named expression and optionally a new positional body."""
    from domains import ast_to_term

    observed = _translate(source, name, collection=collection)
    if retain and "expanded" in observed:
        # Positional binding keeps graph calls independent of the signature
        # used at the original site. Preserve the named term for the registry.
        positions = {p: f"__arg{i}" for i, p in enumerate(parameters)}
        body = ast_to_term.rename_term_vars(json.loads(observed["expanded"]), positions)
        observed["read_root"] = world.inner.add_term_subgraph(body)
    return observed


def _read_site(world, site, **options):
    if site.application is not None:
        return dict(site=site.observation())
    baseline = _readback(world, site.function(site.expression), site.name, site.parameters, **options)
    if "read_error" in baseline:
        raise ValueError(baseline["read_error"])
    return dict(site=site.observation(), site_root=baseline["read_root"], site_term=baseline["expanded"])


def _measure(site, inline, checker):
    """One requested measurement. All decisions about its outcome belong to the graph."""
    import hashlib
    from domains.practice_checks import read

    source = site.raw.decode() if inline is None else site.updated(inline)
    report = read(checker, site.path, source)
    return dict(inline=inline, sha256=hashlib.sha256(source.encode()).hexdigest(), report=report)


def _add_trial(world, study, rows, site, **observed):
    layout = world.s.node(study)["attrs"].get("collection")
    options = {"collection": layout} if layout is not None else {}
    scanning = isinstance(site, tuple)
    if scanning:
        observed["readings"] = [dict(names=names, protected=b"#" in item.raw[item.start:item.end],
                                     **_read_site(world, item)) for names, item in site]
    elif site:
        observed.update(_read_site(world, site, **options))
    trial = world.s.add_node("FunctionTrial", {"owner": world.agent, "new": rows,
                                              "phase": "observing" if scanning else "supplied",
                                              "status": "pending", **observed})
    world.s.add_edge(study, "function_trial", trial)
    return trial


def _run_plan(world, node, site, checker):
    plan = world.s.node(node)["attrs"]["plan"]
    if not callable(checker) or (plan and not 4 <= len(plan) <= 18):
        raise PracticeError("expected a bounded plan for the supplied checks")
    runs = [_measure(site, expression, checker) for expression in plan]
    world.s.set_attr(node, "runs", runs)
    world.s.set_attr(node, "phase", "measured")
    world.s.tick(max_steps=1024)


def _read_program(world, trial, site, output, layout, *, recall=False):
    options = {"collection": layout} if layout is not None else {}
    # A use submits a fresh reading for comparison with the retained
    # program. The graph decides whether that body is still valid.
    reading = dict(options, retain=False) if recall else options
    observed = _readback(world, output["draft"], output["name"], output["parameters"], **reading)
    if output["render_inline"] and "expanded" in observed:
        inline = output.get("inline") or function_site.render(world, json.loads(observed["expanded"]))
        if inline:
            # Reingest exactly the expression prepared for the return
            # site. The graph checks equality before exposing an edit.
            parsed = _translate(site.function(inline), site.name, **options)
            observed.update(rendered=inline, inline_term=parsed.get("expanded"))
    for key, value in observed.items():
        world.s.set_attr(trial, key, value)
    world.s.set_attr(trial, "phase", "read")


def _send(world, study, rows, site, *, reply_to=None, answer=None, recall=False, checker=None):
    scanning = isinstance(site, tuple)
    layout = world.s.node(study)["attrs"].get("collection")
    trial = _add_trial(world, study, rows, site, reply_to=reply_to, answer=answer,
                       recall=recall, test_requested=checker is not None)
    world.s.tick(max_steps=1024)
    output = world.s.node(trial)["attrs"]
    if output["phase"] == "checking":
        _run_plan(world, trial, site, checker)
        output = world.s.node(trial)["attrs"]
    if output["phase"] != "written":
        raise PracticeError("the function draft did not reach the code reader")
    if scanning:
        index = output["location"].get("index")
        site = site[index][1] if index is not None else None
        if site and (output["site"] != site.observation() or b"#" in site.raw[site.start:site.end]):
            raise PracticeError("the selected condition does not match a writable observation")
    _read_program(world, trial, site, output, layout, recall=recall)
    world.s.tick(max_steps=1024)
    attrs = world.s.node(trial)["attrs"]
    if attrs["phase"] != "complete":
        raise PracticeError("the graph did not finish checking the function")
    if attrs["status"] == "unavailable_input":
        if site and site.application is not None:
            raise PracticeError("use distinct, definitely assigned local inputs without shadowing the marker, "
                                "collection fields or builtins, and simple names for integer limits")
        raise PracticeError("use inputs available at this condition, including definitely assigned locals")
    keys = ("name", "parameters", "status", "search", "offered", "called", "reusable", "cuts",
            "source", "verification", "validation", "read_error", "question")
    result = {"lesson_ids": [study.value], "request_id": trial.value, **{k: attrs.get(k) for k in keys}}
    if attrs.get("checks") is not None:
        result["checks"] = attrs["checks"]
    if layout and "record" in layout:
        result["collection"] = attrs["collection"]
    if recall:
        origin = attrs.get("previous")
        result["previous_request"] = origin.value if origin is not None else None
    if scanning:
        result.update(location=attrs["location"], site=None, baseline=None, file_status=attrs["file_status"], patch="")
    if site:
        result.update(site=attrs["site"], baseline=attrs["baseline"], file_status=attrs["file_status"],
                      patch=site.patch(attrs.get("replacement")))
    return result


def _signature(name, parameters):
    _identifier(name, function=True)
    if not isinstance(parameters, (list, tuple)) or not 1 <= len(parameters) <= 3:
        raise ValueError("supply one, two or three parameter names in order")
    for parameter in parameters:
        _identifier(parameter)
    if len(set(parameters)) != len(parameters):
        raise ValueError("use distinct parameter names")


def read_experiment(world, path, source, spec):
    """Give an edit request a readable return expression and labelled examples."""
    required = {"name", "parameters", "examples"}
    if not isinstance(spec, dict) or set(spec) not in (required, required | {"probes"}):
        raise ValueError("supply a function name, parameters, examples and optional probes")
    name, parameters = spec["name"], spec["parameters"]
    _signature(name, parameters)
    rows = _observations(parameters, spec["examples"], False)
    probes = _probes(parameters, spec.get("probes"))
    site = function_site.locate(path, source, name, parameters)
    return dict(name=name, parameters=list(parameters), examples=rows, probes=probes,
                **_read_site(world, site))


def read_contrast(world, path, original, alternative, line):
    """Translate the return expression around a measured edit in both versions."""
    import ast
    import hashlib

    module = ast.parse(original.removeprefix("\ufeff"))
    function, = (f for f in module.body if isinstance(f, ast.FunctionDef) and f.lineno <= line <= f.end_lineno)
    parameters = [p.arg for p in function.args.posonlyargs + function.args.args]
    _signature(function.name, parameters)

    def read(text):
        site = function_site.locate(path, text, function.name, parameters)
        observed = _read_site(world, site)
        frame = hashlib.sha256(site.raw[:site.start] + b"\0" + site.raw[site.end:]).hexdigest()
        return dict(root=observed["site_root"], sha256=observed["site"]["sha256"], frame=frame)

    return dict(name=function.name, parameters=parameters, examples=[], line=line, path=path,
                before=read(original), after=read(alternative))


def read_alternative(world, path, text, trial):
    site = function_site.locate(path, text, trial["name"], trial["parameters"])
    parts = _read_site(world, site)
    return dict(root=parts["site_root"], sha256=parts["site"]["sha256"])


def _observe_records(world, rows):
    """Pass row type observations through the graph before parsing the return site."""
    load_seeds_into(world.s, world.agent, (SEED,))
    sample = world.s.add_node("FunctionRecords", {"owner": world.agent, "phase": "observed", "rows": rows})
    try:
        world.s.add_edge(world.agent, "observes_records", sample)
        world.s.tick(max_steps=1024)
        shape = world.s.node(sample)["attrs"].get("shape")
        if not shape:
            raise PracticeError("the graph did not read the record observations")
        if "error" in shape:
            raise PracticeError(shape["error"])
        return shape["fields"]
    finally:
        world.s.remove_node(sample)


def _prepare(world, name, parameters, examples, *, path=None, working=None, probes=None, choices=None,
             predicate=False, target_site=None, observed=None, threshold=False, collection=None, checker=None):
    _signature(name, parameters)
    if checker is not None and (not callable(checker) or collection is None or path is None or working is None):
        raise ValueError("testing a function needs a collection, a working file and a checker")
    if type(predicate) is not bool:
        raise ValueError("predicate must be true or false")
    if type(threshold) is not bool:
        raise ValueError("threshold must be true or false")
    if threshold and (not predicate or len(parameters) != 1 or choices is not None or observed is not None
                      or (path is not None and target_site is None)):
        raise ValueError("a threshold needs one predicate input, no choices or observed, and a site for a file")
    if predicate:
        if probes is not None:
            raise ValueError("predicate questions use the full ordering grid")
        if choices is None:
            choices = []
    if collection is not None:
        from domains import practice_collections as tables

        if predicate or choices is not None or observed is not None:
            raise ValueError("supply collection examples separately from scalar and condition options")
        if isinstance(collection, dict) and "record" in collection and "fields" not in collection:
            types = tables.observed_types(parameters[0], examples)
            collection = dict(collection, fields=_observe_records(world, types))
        collection = tables.layout(name, parameters, collection)
        rows = tables.observations(parameters, collection, examples)
        probes = tables.probes(parameters, collection, probes)
    else:
        rows = _observations(parameters, examples, predicate)
        probes = _probes(parameters, probes)
    if choices is not None:
        if (not isinstance(choices, (tuple, list)) or len(choices) > 3
                or any(type(i) is not int or abs(i) >= 2**31 for i in choices)
                or len(set(choices)) != len(choices)):
            raise ValueError("supply up to three distinct integer literals for selection")
        choices = list(choices)
    comparison = None
    if observed is not None:
        comparison = dict(observed=_observations(parameters, observed, True), desired=rows)
    site = function_site.locate(path, working, name, parameters, predicate=predicate, target_site=target_site,
                                discover=comparison is not None, threshold=threshold, collection=collection)
    attributes = dict(owner=world.agent, name=name, parameters=list(parameters), probes=probes,
                      choices=choices, predicate=predicate, threshold=threshold,
                      comparison=comparison, collection=collection)
    return attributes, rows, site


def _study(world, attributes):
    study = world.s.add_node("FunctionPractice", attributes)
    world.s.add_edge(world.agent, "practises_function", study)
    return study


def learn(world, name, parameters, examples, *, path=None, working=None, probes=None, choices=None,
          predicate=False, target_site=None, observed=None, threshold=False, collection=None, checker=None):
    """Start a named function from typed observations on this agent."""
    attributes, rows, site = _prepare(world, name, parameters, examples, path=path, working=working,
                                      probes=probes, choices=choices, predicate=predicate, target_site=target_site,
                                      observed=observed, threshold=threshold, collection=collection, checker=checker)
    load_seeds_into(world.s, world.agent, (SEED,))
    return _send(world, _study(world, attributes), rows, site, checker=checker)


def learn_functions(world, functions, *, path, working, checker):
    """Translate observations for one graph comparison across a set of return sites."""
    from domains.code_practice import _patch

    if not callable(checker) or not isinstance(functions, (list, tuple)) or not 2 <= len(functions) <= 4:
        raise ValueError("give two to four collection functions and a checker")
    prepared = []
    for spec in functions:
        if (not isinstance(spec, dict) or set(spec) - {"probes"} != {"name", "parameters", "examples", "collection"}):
            raise ValueError("give name, parameters, collection, examples and optional probes for each function")
        prepared.append(_prepare(world, path=path, working=working, checker=checker, **spec))
    sites = function_site.ReturnSites(tuple(site for _, _, site in prepared))
    if len({s.name for s in sites.sites}) != len(prepared):
        raise ValueError("give distinct function names in one file")
    load_seeds_into(world.s, world.agent, (SEED,))
    group = world.s.add_node("FunctionGroup", {"owner": world.agent, "site": sites.sites[0].observation()})
    world.s.add_edge(world.agent, "checks_functions", group)
    members = []
    for position, (attributes, rows, site) in enumerate(prepared):
        study = _study(world, attributes)
        trial = _add_trial(world, study, rows, site, group=group, position=position, test_requested=True)
        world.s.add_edge(group, "checks_member", trial)
        members.append(trial)
    world.s.set_attr(group, "members", members)
    world.s.set_attr(group, "phase", "supplied")
    world.s.tick(max_steps=1024)
    if world.s.node(group)["attrs"]["phase"] != "checking":
        raise PracticeError("the function group did not reach the checker")
    _run_plan(world, group, sites, checker)
    for (attributes, _, site), trial in zip(prepared, members, strict=True):
        output = world.s.node(trial)["attrs"]
        if output["phase"] != "written":
            raise PracticeError("a grouped function did not reach the code reader")
        _read_program(world, trial, site, output, attributes["collection"])
    world.s.tick(max_steps=1024)
    decision = world.s.node(group)["attrs"]
    if decision["phase"] != "complete":
        raise PracticeError("the graph did not finish checking the function group")
    results = [world.s.node(member)["attrs"] for member in members]
    if decision["accepted"] and not all(row.get("adopted") for row in results):
        raise PracticeError("the graph did not retain every member of the group")
    replacements = decision.get("replacements")
    patch = _patch(path, working, sites.updated(replacements)) if replacements else ""
    return dict(status=decision["status"], file_status=decision["file_status"],
                checks=decision["checks"], combinations=decision["count"],
                request_id=group.value, lesson_ids=[study.value for study in decision["lessons"]], patch=patch,
                functions=[{key: row.get(key) for key in ("name", "collection", "baseline", "validation", "question")}
                           for row in results])


def answer_question(world, request_id, output, *, path=None, working=None, target_site=None):
    """Deliver a label addressed to an exact request. The graph binds the inputs."""
    if type(request_id) is not int or not 0 <= request_id < 2**32:
        raise ValueError("expected a world-local function request ID")
    request = NodeID(request_id)
    if request not in world.s.nodes("FunctionTrial"):
        raise ValueError("unknown function request in this agent")
    trial = world.s.node(request)["attrs"]
    study = trial.get("study")
    if (study is None or not world.inner.has_edge(world.agent, "practises_function", study)
            or not world.inner.has_edge(study, "function_trial", request)):
        raise ValueError("unknown function request in this agent")
    data = world.s.node(study)["attrs"]
    predicate = data.get("predicate", False)
    if data.get("collection") is not None:
        from domains import practice_collections as tables
        mapping = isinstance((trial.get("question") or {}).get("draft", output), dict)
        output = tables.output(output, data["collection"], mapping=mapping)
    else:
        _output(output, predicate)
    site = function_site.locate(path, working, data["name"], data["parameters"], predicate=predicate,
                                target_site=target_site, discover=data.get("comparison") is not None,
                                threshold=data.get("threshold", False), collection=data.get("collection"))
    load_seeds_into(world.s, world.agent, (SEED,))
    return _send(world, study, [], site, reply_to=request, answer=output)


def recall(world, lesson_id, *, path=None, working=None, target_site=None):
    """Request a saved expression with no new evidence."""
    return _follow(world, lesson_id, (), path, working, target_site, recall=True)


def challenge(world, lesson_id, examples, *, path=None, working=None, target_site=None):
    """Present additional independently labelled inputs, including counterexamples."""
    return _follow(world, lesson_id, examples, path, working, target_site, recall=False)


def _follow(world, lesson_id, examples, path, working, target_site, *, recall):
    if type(lesson_id) is not int or not 0 <= lesson_id < 2**32:
        raise ValueError("expected a world-local function practice ID")
    study = NodeID(lesson_id)
    if not world.inner.has_edge(world.agent, "practises_function", study):
        raise ValueError("unknown function practice in this agent")
    data = world.s.node(study)["attrs"]
    predicate = data.get("predicate", False)
    if recall:
        rows = []
    elif data.get("collection") is not None:
        from domains import practice_collections as tables
        rows = tables.observations(data["parameters"], data["collection"], examples)
    else:
        rows = _observations(data["parameters"], examples, predicate)
    site = function_site.locate(path, working, data["name"], data["parameters"], predicate=predicate,
                                target_site=target_site, discover=not recall and data.get("comparison") is not None,
                                threshold=data.get("threshold", False), collection=data.get("collection"))
    load_seeds_into(world.s, world.agent, (SEED,))
    return _send(world, study, rows, site, recall=recall)
