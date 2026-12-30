"""Present a source view and deliver the comparisons requested for an incomplete instruction."""
from pathlib import Path

from substrate_rs import NodeID

from domains import binding_transfer, code_practice


def _sample(coverage, path, working):
    """Decode one test run. The graph checks labels, source and agreement."""
    report, records = coverage(path, working)
    parent = binding_transfer._checks(report)
    if not isinstance(records, list) or len(records) > 4096:
        raise ValueError("supply a list of at most 4096 coverage records")
    traces, budget = [], 65536
    limit = working.count("\n") + 1
    for row in records:
        if (not isinstance(row, dict) or not {"check", "path", "lines"} <= row.keys()
                or any(not isinstance(row[key], str) or not row[key].isprintable()
                       or not 1 <= len(row[key].encode()) <= 1024 for key in ("check", "path"))
                or not isinstance(row["lines"], list) or len(row["lines"]) > budget
                or any(type(i) is not int or not 1 <= i <= limit for i in row["lines"])):
            raise ValueError("give check names, paths and bounded source lines for coverage")
        budget -= len(row["lines"])
        traces.append(dict(check=row["check"], path=row["path"], lines=sorted(set(row["lines"]))))
    return dict(parent=parent, traces=sorted(traces, key=lambda t: (t["check"], t["path"])))


def preview(world, path, working, instruction, checker, coverage=None, trial_budget=None, same_context=False, within=False):
    if type(within) is not bool or (within and not callable(coverage)):
        raise ValueError("provide coverage when filling words inside a record")
    if type(same_context) is not bool:
        raise ValueError("same_context must be a boolean")
    if trial_budget is not None and (type(trial_budget) is not int or not 2 <= trial_budget <= 256):
        raise ValueError("choose a trial budget from 2 to 256 suite runs")
    if not callable(checker):
        raise ValueError("give a trusted checker for a missing word")
    source, = code_practice.source_files({path: working}, None, 1)
    markers = binding_transfer.instruction_words(instruction).count(("word", "?"))
    if markers not in (1, 2, 3) or markers >= 2 and not callable(coverage):
        raise ValueError("mark one to three missing words with separate ? and supply coverage for multiple words")
    cue = binding_transfer.interpret(world, instruction, checker=True)
    binding = world.s.node(cue)["attrs"]
    metadata = dict(path=path, before=source["sha256"], after=source["sha256"], method="instruction",
                    request_id=cue.value, lesson_ids=[], given=[], kept=[], changed=[], questions=[], patch="")
    if binding["status"] != "selected":
        return dict(metadata, status="needs_clarification", pattern=binding["status"],
                    candidate_lessons=sorted(n.value for n in binding.get("matches", ())),
                    candidate_routines=sorted(n.value for n in binding.get("routines", ())))

    lesson, = binding["matches"]
    unit = world.s.node(lesson)["attrs"].get("unit")
    language = code_practice.LANGUAGE[Path(path).suffix]
    rows = (code_practice.units(working, language, unit, typed_children=True, nested=True, named_extras=within)
            if unit else code_practice.lines(working, language))
    readings = [dict(fields=row.fields, groups=row.groups, subject=row.subject, line=row.line,
                     context=row.context if same_context or within else ())
                for row in rows if row.fields]
    world.s.set_attr(cue, "source", source)
    world.s.set_attr(cue, "unit", unit)
    world.s.set_attr(cue, "word_budget", trial_budget)
    world.s.set_attr(cue, "word_context", same_context)
    world.s.set_attr(cue, "word_within", within)
    world.s.set_attr(cue, "readings", readings)
    world.s.set_attr(cue, "word_phase", "observed")
    world.s.tick(max_steps=1024)
    scan = world.s.node(cue)["attrs"]
    if scan["word_phase"] != "planned":
        raise ValueError("the graph did not finish reading the vocabulary")
    plan = scan["word_plan"]
    observations = [_sample(coverage, request["path"], working) for request in plan.get("coverage", ())]
    if observations:
        world.s.set_attr(cue, "coverage_readings", observations)
        world.s.set_attr(cue, "word_phase", "traced")
        world.s.tick(max_steps=1024)
        scan = world.s.node(cue)["attrs"]
        if scan["word_phase"] != "planned":
            raise ValueError("the graph did not finish locating the input word")
        plan = scan["word_plan"]

    def observe(words):
        return code_practice.preview_files(world, {path: working}, lesson_id=lesson.value, checker=checker, within=within,
                                           instruction=" ".join(word for _, word in words), _word_cue=cue)

    # Every ordinary edit request measures the same original file.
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
    runs = len(observations) + sum(1 + len(world.s.node(t)["attrs"]["effect"]["tested"]) for t in attempts)
    summary = dict(result, request_id=cue.value, words=plan.get("words", []), count=plan.get("count", 0), runs=runs,
                   index=plan.get("index"),
                   attempts=[t["request_id"] for t in trials], instruction=instruction)
    for key in ("pool", "shared"):
        if plan.get(key) is not None:
            summary[key] = plan[key]
    if "location" in plan:
        summary["location"] = result.get("location") or plan["location"]
        summary["inputs"] = plan.get("inputs", [])
    else:
        summary.pop("location", None)
    if trial_budget is not None or result["status"] == "ambiguous_input":
        summary.update(budget=trial_budget, upper_bound=plan.get("cost"))
    if result.get("chosen") is not None:
        return dict(trials[result["chosen"]], completion=summary)
    return dict(metadata, status="needs_clarification", pattern=result["status"], completion=summary)
