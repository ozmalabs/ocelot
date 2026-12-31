"""Present a source view and deliver the comparisons requested for an incomplete instruction."""
from pathlib import Path
from types import CodeType
import warnings

from substrate_rs import NodeID

from domains import binding_transfer, code_practice, practice_checks, practice_keywords
from domains.repository_snapshot import MAX_COMPARISON_FILES


def _line_table(source):
    """Report every code object associated with each bytecode line. Never run the module."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        stack = [compile(source, "<source>", "exec", dont_inherit=True, optimize=0)]
    result = {}
    while stack:
        code = stack.pop()
        stack.extend(item for item in code.co_consts if isinstance(item, CodeType))
        lines = {n for start, end, n in code.co_lines() if n and start < end}
        for line in sorted(lines):
            result.setdefault(str(line), []).append((code.co_name, code.co_firstlineno))
    return result


def _ranges(data, frames, positions):
    """Translate CPython's line-relative UTF-8 offsets to parser byte offsets."""
    if not isinstance(positions, list) or len(positions) != len(frames) or data is None:
        raise ValueError("give one traceback position per frame in a supplied file")
    if not frames:
        return []
    rows = data.encode().split(b"\n")
    starts = [0]
    for row in rows:
        starts.append(starts[-1] + len(row) + 1)

    def offset(line, col):
        if 1 <= line <= len(rows):
            raw = rows[line - 1].removesuffix(b"\r")
            if 0 <= col <= len(raw) and (col == len(raw) or raw[col] & 0xC0 != 0x80):
                return starts[line - 1] + col
        raise ValueError("traceback position outside the source or inside a UTF-8 character")

    result = []
    for line, span in zip(frames, positions):
        if span is None:
            result.append(None)
            continue
        if (not isinstance(span, list) or len(span) != 4 or any(type(v) is not int for v in span)
                or span[0] != line):
            raise ValueError("give a traceback position starting on the reported line")
        start, end = offset(line, span[2]), offset(span[1], span[3])
        if start >= end:
            raise ValueError("give a nonempty traceback position")
        result.append((start, end))
    return result


def _sample(coverage, sources, *, require_frame=False, rejected_keyword=False):
    """Decode one test run. The graph checks labels, source and agreement."""
    if len(sources) == 1:
        path, = sources
        report, records = coverage(path, sources[path])
    else:
        report, records = coverage(dict(sources))
    parent = binding_transfer._checks(report, limit=MAX_COMPARISON_FILES)
    if len(parent["passed"]) + len(parent["failed"]) > 128:
        raise ValueError("use up to 128 checks per placement experiment")
    if not isinstance(records, list) or len(records) > 4096:
        raise ValueError("supply a list of at most 4096 coverage records")
    traces, budget = [], 65536
    lengths = {name: text.count("\n") + 1 for name, text in sources.items()}
    limit = max(lengths.values())
    for row in records:
        if (not isinstance(row, dict) or not {"check", "path", "lines"} <= row.keys()
                or any(not isinstance(row[key], str) or not row[key].isprintable()
                       or not 1 <= len(row[key].encode()) <= 1024 for key in ("check", "path"))
                or not isinstance(row["lines"], list) or len(row["lines"]) > budget
                or any(type(i) is not int or not 1 <= i <= lengths.get(row["path"], limit) for i in row["lines"])):
            raise ValueError("give check names, paths and bounded source lines for coverage")
        budget -= len(row["lines"])
        item = dict(check=row["check"], path=row["path"], lines=sorted(set(row["lines"])))
        if require_frame:
            frames = row.get("frames", [])
            if (not isinstance(frames, list) or len(frames) > budget or
                    any(type(i) is not int or not 1 <= i <= lengths.get(row["path"], limit) for i in frames)):
                raise ValueError("give bounded source lines for traceback frames")
            budget -= len(frames)
            item["frames"] = list(frames)
            if "positions" in row:
                item["ranges"] = _ranges(sources.get(row["path"]), frames, row["positions"])
        if rejected_keyword and "events" in row:
            if "call" in row:
                raise ValueError("supply one call or a sequence of failures")
            item["events"] = practice_keywords.events(row["events"], lengths.get(row["path"], limit))
        if rejected_keyword and "call" in row:
            item["call"] = practice_keywords.observation(row["call"], lengths.get(row["path"], limit))
        traces.append(item)
    return dict(parent=parent, traces=sorted(traces, key=lambda t: (t["check"], t["path"])))


def _versions(source):
    files = source.get("files", [source])
    items = [dict(path=f["path"], before=f["sha256"], after=f["sha256"]) for f in files]
    return dict(files=items) if len(files) > 1 else items[0]


def preview(world, path, working, instruction, checker, coverage=None, trial_budget=None, same_context=False,
            within=False, compare_bindings=False, require_frame=False):
    source, = code_practice.source_files({path: working}, None, 1)
    cue, run = _prepare(world, {path: working}, source, [path], instruction, checker, coverage,
                        trial_budget, same_context, within, compare_bindings=compare_bindings, require_frame=require_frame)
    return _measure(world, cue, **run)


def _prepare(world, sources, source, paths, instruction, checker, coverage, trial_budget, same_context, within,
             comparison=None, compare_bindings=False, require_frame=False):
    if type(within) is not bool or (within and not callable(coverage)):
        raise ValueError("provide coverage when filling words inside a record")
    if type(same_context) is not bool:
        raise ValueError("same_context must be a boolean")
    if trial_budget is not None and (type(trial_budget) is not int or not 2 <= trial_budget <= 256):
        raise ValueError("choose a trial budget from 2 to 256 suite runs")
    if not callable(checker):
        raise ValueError("give a trusted checker for a missing word")
    markers = binding_transfer.instruction_words(instruction).count(("word", "?"))
    if type(require_frame) is not bool or (require_frame and not (within or markers >= 2)):
        raise ValueError("require a frame with two or three gaps or a --within instruction")
    if type(compare_bindings) is not bool or (compare_bindings and (trial_budget is None or not within and markers != 3)):
        raise ValueError("compare bindings with a trial budget and either three gaps or --within")
    if markers not in (1, 2, 3) or markers >= 2 and not callable(coverage):
        raise ValueError("mark one to three missing words with separate ? and supply coverage for multiple words")
    cue = binding_transfer.interpret(world, instruction, checker=True)
    binding = world.s.node(cue)["attrs"]
    metadata = dict(_versions(source), method="instruction",
                    request_id=cue.value, lesson_ids=[], given=[], kept=[], changed=[], questions=[], patch="")
    if binding["status"] != "selected":
        metadata.update(status="needs_clarification", pattern=binding["status"],
                        candidate_lessons=sorted(n.value for n in binding.get("matches", ())),
                        candidate_routines=sorted(n.value for n in binding.get("routines", ())))
        return cue, dict(metadata=metadata)

    lesson, = binding["matches"]
    unit = world.s.node(lesson)["attrs"].get("unit")
    readings = []
    extents = []
    tables = {}
    for path in paths:
        working = sources[path]
        language = code_practice.LANGUAGE[Path(path).suffix]
        rows = (code_practice.units(working, language, unit, typed_children=True, nested=True, named_extras=within)
                if unit else code_practice.lines(working, language))
        readings.extend(dict(path=path, fields=row.fields, groups=row.groups, subject=row.subject, line=row.line,
                             origin=row.origin, child_scope=row.child_scope,
                             context=row.context if same_context or within else ()) for row in rows if row.fields)
        if within and language == "python" and any(r.context[:1] == ("parameters",) for r in rows):
            tables[path] = _line_table(working)
        if require_frame and unit and not within:
            extents.extend(row.extent for row in rows if row.fields)
    if extents:
        world.s.set_attr(cue, "word_extents", extents)
    if tables:
        world.s.set_attr(cue, "line_tables", tables)
    world.s.set_attr(cue, "source", source)
    world.s.set_attr(cue, "read_paths", paths)
    world.s.set_attr(cue, "unit", unit)
    world.s.set_attr(cue, "word_budget", trial_budget)
    world.s.set_attr(cue, "word_context", same_context)
    world.s.set_attr(cue, "word_bindings", compare_bindings)
    world.s.set_attr(cue, "word_frame", require_frame)
    world.s.set_attr(cue, "word_within", within)
    if comparison is not None:
        world.s.set_attr(cue, "comparison", comparison)
    world.s.set_attr(cue, "readings", readings)
    world.s.set_attr(cue, "word_phase", "observed")
    world.s.tick(max_steps=1024)
    scan = world.s.node(cue)["attrs"]
    if scan["word_phase"] != "planned":
        raise ValueError("the graph did not finish reading the vocabulary")
    plan = scan["word_plan"]
    observations = []
    if plan.get("coverage"):
        if comparison is None:
            observations = [_sample(coverage, sources, require_frame=require_frame) for _ in plan["coverage"]]
            world.s.set_attr(cue, "coverage_readings", observations)
        world.s.set_attr(cue, "word_phase", "traced")
        world.s.tick(max_steps=1024)
        scan = world.s.node(cue)["attrs"]
        if scan["word_phase"] != "planned":
            raise ValueError("the graph did not finish locating the input word")
        plan = scan["word_plan"]

    def observe(words):
        checks = dict(check_files=checker) if len(sources) > 1 else dict(checker=checker)
        return code_practice.preview_files(world, sources, lesson_id=lesson.value, **checks, within=within,
                                           instruction=" ".join(word for _, word in words), _word_cue=cue)

    return cue, dict(metadata=metadata, plan=plan, observe=observe, instruction=instruction,
                     trial_budget=trial_budget, require_frame=require_frame, samples=len(observations))


def _measure(world, cue, *, metadata, plan=None, observe=None, instruction=None,
             trial_budget=None, require_frame=False, samples=0):
    """Deliver the ordered trials on the original snapshot after the graph releases them."""
    if plan is None:
        return metadata
    trials = [observe(words) for words in plan.get("order", ())]
    attempts = [NodeID(t["request_id"]) for t in trials]
    world.s.set_attr(cue, "attempts", attempts)
    world.s.set_attr(cue, "word_phase", "measured")
    world.s.tick(max_steps=1024)
    reply = world.s.node(cue)["attrs"]
    if reply["word_phase"] != "complete":
        raise ValueError("the graph did not finish comparing the instructions")
    result = reply["completion"]
    # A refuted proposal omits its public summary. The original and
    # every measured version still count toward the cost of the request.
    runs = samples + sum(1 + len(world.s.node(t)["attrs"]["effect"]["tested"]) for t in attempts)
    summary = dict(result, request_id=cue.value, words=plan.get("words", []), count=plan.get("count", 0), runs=runs,
                   index=plan.get("index"),
                   attempts=[t["request_id"] for t in trials], instruction=instruction)
    for key in ("pool", "shared", "bindings", "carried"):
        if plan.get(key) is not None:
            summary[key] = plan[key]
    if "location" in plan:
        summary["location"] = result.get("location") or plan["location"]
        summary["inputs"] = plan.get("inputs", [])
    else:
        summary.pop("location", None)
    if trial_budget is not None or result["status"] == "ambiguous_input":
        summary.update(budget=trial_budget, upper_bound=plan.get("cost"))
    if require_frame:
        summary["require_frame"] = True
    if result.get("chosen") is not None:
        return dict(trials[result["chosen"]], completion=summary)
    return dict(metadata, status="needs_clarification", pattern=result["status"], completion=summary)


def compare(world, sources, *, checker, coverage, trial_budget=32, require_frame=False, compare_bindings=False,
            rejected_keyword=False, joint_keyword=False, follow_keyword=False):
    """Read the checks requested by the graph and render its chosen result."""
    if type(trial_budget) is not int or not 2 <= trial_budget <= 256:
        raise ValueError("choose a trial budget from 2 to 256 suite runs")
    if not callable(checker) or not callable(coverage):
        raise ValueError("provide both a trusted checker and coverage")
    if type(require_frame) is not bool:
        raise ValueError("require_frame must be a boolean")
    if type(compare_bindings) is not bool or (compare_bindings and len(sources) != 1):
        raise ValueError("compare bindings across lessons in one source file")
    files = code_practice.source_files(sources, None, MAX_COMPARISON_FILES)
    files.sort(key=lambda row: row["path"])
    sources = dict(sorted(sources.items()))
    languages = {code_practice.LANGUAGE[Path(path).suffix] for path in sources}
    if len(languages) != 1:
        raise ValueError("use sources in one language per comparison")
    language, = languages
    if not all(type(flag) is bool for flag in (rejected_keyword, joint_keyword, follow_keyword)):
        raise ValueError("keyword comparison modes must be boolean")
    if joint_keyword and follow_keyword:
        raise ValueError("choose two initial calls or follow one failing call")
    rejected_keyword = rejected_keyword or joint_keyword or follow_keyword
    if rejected_keyword and (len(files) != 1 or language != "python" or require_frame or compare_bindings):
        raise ValueError("compare a rejected keyword on one Python file without other evidence modes")
    source = dict(files=files) if len(files) > 1 else files[0]
    binding_transfer.ensure_native_seeds(world.s, world.agent, (binding_transfer.SEED,))
    survey = binding_transfer._add(world, world.agent, "compares_lessons", "BindingComparison",
                                   phase="requested", language=language, source=source, budget=trial_budget,
                                   require_frame=require_frame, compare_bindings=compare_bindings)
    if rejected_keyword:
        world.s.set_attr(survey, "rejected_keyword", True)
        world.s.set_attr(survey, "joint_keyword", joint_keyword)
        if follow_keyword:
            world.s.set_attr(survey, "follow_keyword", True)
        world.s.set_attr(survey, "declarations", practice_keywords.declarations(next(iter(sources.values()))))
    world.s.tick(max_steps=1024)
    initial = world.s.node(survey)["attrs"]
    if initial["phase"] != "planned":
        raise ValueError("the graph did not finish looking up the learned instructions")
    if follow_keyword and initial.get("can_follow") is not True:
        raise ValueError("the saved session cannot follow calls")
    plan = initial["plan"]
    readings = [_sample(coverage, sources, require_frame=require_frame, rejected_keyword=rejected_keyword)
                for _ in plan["coverage"]]
    world.s.set_attr(survey, "coverage_readings", readings)
    world.s.set_attr(survey, "phase", "sampled")
    world.s.tick(max_steps=1024)
    observer = practice_checks.LastVersion(checker) if follow_keyword else checker
    first = _execute(world, survey, sources, source, observer, coverage, len(readings))
    receipt = world.s.node(survey)["attrs"]
    if not receipt.get("next_comparison"):
        return first
    child = receipt["next_comparison"]
    # The graph issued the second comparison on the same original
    # source and already holds both original coverage observations.
    final = _execute(world, child, sources, source, checker, coverage, 0)
    report, previous = final["lesson_comparison"], first["lesson_comparison"]
    probe = receipt["probe"]
    report.update(first=previous, intermediate=probe["sha256"], next_rejection=receipt["dependency"]["observed"],
                  budget=trial_budget, runs=previous["runs"] + len(receipt["intermediate_readings"]) + report["runs"])
    if "failed" in probe:
        report["intermediate_failures"] = probe["failed"]
    if report["upper_bound"] is not None:
        report["upper_bound"] += previous["upper_bound"]
    return final


def _execute(world, survey, sources, source, checker, coverage, samples):
    mapped = world.s.node(survey)["attrs"]
    trial_budget = mapped["budget"]
    require_frame = mapped.get("require_frame", False)
    compare_bindings = mapped.get("compare_bindings", False)
    rejected_keyword = mapped.get("rejected_keyword", False)
    plan = mapped["plan"]
    if mapped["phase"] != "scoped":
        raise ValueError("the graph did not finish locating the files")
    scope = mapped["scope"]
    phrases = [" ".join(value for _, value in words) for words in scope["order"]]
    prepared = [_prepare(world, sources, source, scope["paths"], phrase, checker, coverage,
                         trial_budget=mode["budget"], same_context=mode["context"], within=mode["within"],
                         comparison=survey, compare_bindings=mode["bindings"], require_frame=require_frame)
                for phrase, mode in zip(phrases, scope.get("modes", []), strict=True)]
    world.s.set_attr(survey, "prepared", [cue for cue, run in prepared])
    world.s.set_attr(survey, "phase", "prepared")
    world.s.tick(max_steps=1024)
    located = world.s.node(survey)["attrs"]
    if located["phase"] != "located":
        raise ValueError("the graph did not finish budgeting the lesson checks")
    reservation = located["reservation"]
    answers = [_measure(world, prepared[i][0], **prepared[i][1]) for i in reservation["order"]]
    results = [NodeID(item.get("completion", item)["request_id"]) for item in answers]
    world.s.set_attr(survey, "results", results)
    world.s.set_attr(survey, "phase", "measured")
    world.s.tick(max_steps=1024)
    receipt = world.s.node(survey)["attrs"]
    if receipt["phase"] == "inspect":
        probe = receipt["probe"]
        name, = sources
        text = checker.read(name, probe["sha256"])
        observations = [_sample(coverage, {name: text}, rejected_keyword=True) for _ in probe["order"]]
        world.s.set_attr(survey, "intermediate_declarations", practice_keywords.declarations(text))
        world.s.set_attr(survey, "intermediate_readings", observations)
        world.s.set_attr(survey, "phase", "traced")
        world.s.tick(max_steps=1024)
        receipt = world.s.node(survey)["attrs"]
    if receipt["phase"] != "complete":
        raise ValueError("the graph did not finish comparing the lessons")
    outcome = receipt["outcome"]
    comparisons = []
    for index, answer in zip(reservation["order"], answers, strict=True):
        phrase = phrases[index]
        detail = answer.get("completion", {})
        after = dict(files=answer["files"]) if "files" in answer else dict(after=answer["after"])
        comparisons.append(dict(after, request=phrase, status=detail.get("status", answer["pattern"]),
                                instruction=answer.get("instruction"),
                                lines=answer["changed"], runs=detail.get("runs", 0)))
    report = dict(outcome, request_id=survey.value, budget=trial_budget, upper_bound=reservation["cost"],
                  paths=scope["paths"],
                  eligible=plan["eligible"], total=plan["total"], alternatives=comparisons,
                  excluded=[dict(lesson_id=row["lesson"].value, reason=row["reason"])
                            for row in mapped["catalog"] if "reason" in row],
                  runs=samples + sum(row["runs"] for row in comparisons))
    if receipt.get("probe") and not receipt.get("next_comparison"):
        report.update(intermediate=receipt["probe"]["sha256"], upper_bound=receipt["probe"]["cost"])
        report["runs"] += len(receipt.get("intermediate_readings", []))
    if rejected_keyword:
        report["rejected_keyword"] = receipt.get("argument")
    if compare_bindings or rejected_keyword:
        report["planned"] = [dict(request=phrase, status=slot["status"], runs=slot["charge"] if slot["known"] else None)
                             for phrase, slot in zip(phrases, reservation["slots"])]
    if require_frame:
        report["require_frame"] = True
    if outcome.get("chosen") is not None:
        return dict(answers[outcome["chosen"]], lesson_comparison=report)
    return dict(_versions(source), method="compare",
                request_id=survey.value, lesson_ids=[], given=[], kept=[], changed=[], questions=[], patch="",
                status="needs_clarification", pattern=outcome["status"], lesson_comparison=report)
