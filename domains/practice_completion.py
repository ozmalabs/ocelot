"""Present a source view and deliver the comparisons requested for an incomplete instruction."""
from pathlib import Path

from substrate_rs import NodeID

from domains import binding_transfer, code_practice


def preview(world, path, working, instruction, checker):
    if not callable(checker):
        raise ValueError("give a trusted checker for a missing word")
    source, = code_practice.source_files({path: working}, None, 1)
    if binding_transfer.instruction_words(instruction).count(("word", "?")) != 1:
        raise ValueError("give one missing word written as a separate ?")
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
    rows = (code_practice.units(working, language, unit, typed_children=True, nested=True)
            if unit else code_practice.lines(working, language))
    readings = [dict(fields=row.fields, groups=row.groups, subject=row.subject) for row in rows]
    world.s.set_attr(cue, "source", source)
    world.s.set_attr(cue, "unit", unit)
    world.s.set_attr(cue, "readings", readings)
    world.s.set_attr(cue, "word_phase", "observed")
    world.s.tick(max_steps=1024)
    scan = world.s.node(cue)["attrs"]
    if scan["word_phase"] != "planned":
        raise ValueError("the graph did not finish reading the vocabulary")
    plan = scan["word_plan"]

    def observe(words):
        return code_practice.preview_files(world, {path: working}, lesson_id=lesson.value, checker=checker,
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
    runs = sum(1 + len(world.s.node(t)["attrs"]["effect"]["tested"]) for t in attempts)
    summary = dict(result, request_id=cue.value, words=plan.get("words", []), count=plan.get("count", 0), runs=runs,
                   index=plan.get("index"),
                   attempts=[t["request_id"] for t in trials], instruction=instruction)
    if result.get("chosen") is not None:
        return dict(trials[result["chosen"]], completion=summary)
    return dict(metadata, status="needs_clarification", pattern=result["status"], completion=summary)
