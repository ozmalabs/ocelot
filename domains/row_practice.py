"""Present line observations and check the syntax of one graph-proposed insertion."""
from hashlib import sha256
from pathlib import Path

from domains import binding_transfer
from domains.code_practice import LANGUAGE, _patch, lines


def _data(rows):
    # The first two observations describe neighbouring text, which
    # changes on the two sides of every insertion.
    return [((r.prefix, r.ending, r.context[2:], r.groups), r.fields) for r in rows]


def _read(text, language, stage):
    return lines(text, language, stage, outer_names=True)


def _render(working, rows, language, proposal):
    start, index, output = (proposal[k] for k in ("start", "index", "output"))
    if not 0 <= start < len(rows) or not 0 <= index <= len(rows) or not output:
        raise ValueError("invalid row insertion")
    model = rows[start]
    text = "".join(model.render(fields) for fields in output)
    offset = sum(len(r.render(r.fields)) for r in rows[:index])
    result = working[:offset] + text + working[offset:]
    expected = _data(rows)
    form, _ = expected[start]
    expected[index:index] = [(form, fields) for fields in output]
    if _data(_read(result, language, "proposed edit")) != expected:
        raise ValueError("inserting the rows would change their fields or surroundings")
    return text, result


def preview(world, working, snapshot, *, parent=None, answer=None):
    path = snapshot["path"]
    language = LANGUAGE[Path(path).suffix]
    current = _read(working, language, "working file")
    if answer is None:
        original = _read(parent, language, "original file")
        request = binding_transfer.compare_rows(world, _data(original), _data(current), snapshot=snapshot)
    else:
        request = binding_transfer.answer_rows(world, *answer, snapshot=snapshot)
    decision = world.s.node(request)["attrs"]["decision"]
    state = decision["status"]
    if state == "stale":
        raise ValueError("answer an open row question against the same working file and contents")
    result = dict(status="no_change", method="rows", pattern=state, request_id=request.value, lesson_ids=[],
                  given=[], kept=[], changed=[], questions=[], patch="", path=path,
                  before=snapshot["sha256"], after=snapshot["sha256"])
    if "starts" in decision:
        result.update(status="needs_clarification", destinations=[i + 1 for i in decision["starts"]])
    if "proposal" not in decision:
        return result
    proposal = decision["proposal"]
    text, updated = _render(working, current, language, proposal)
    patch = _patch(path, working, updated)
    digest = sha256(updated.encode()).hexdigest()
    observation = dict(path=path, before=snapshot["sha256"], after=digest)
    reply = binding_transfer.rendered(world, request, [observation], sha256(patch.encode()).hexdigest(),
                                      review=state == "review")
    if reply.get("refutations"):
        result.update(status="needs_clarification", pattern="refuted",
                      refutations=binding_transfer.refutations(reply))
        return result
    index, count = proposal["index"], len(proposal["output"])
    if state == "review":
        given = list(range(decision["position"] + 1, decision["position"] + 1 + count))
        omitted = [dict(field=i + 1, values=[current[line - 1].fields[i][1] for line in given])
                   for i in proposal["omitted"]]
        facts = dict(pairs=decision["count"], source=decision["source"] + 1, target=proposal["start"] + 1,
                     length=proposal["length"], insert=index + 1, count=count, basis=proposal["basis"],
                     routes=proposal["relation"]["routes"], omitted=omitted)
        question = dict(line=index + 1, options={"use": text, "keep": ""}, covers=[dict(line=index + 1)])
        result.update(status="needs_clarification", correspondence=facts, given=given, questions=[question])
    elif state == "prediction":
        result.update(status="preview", changed=list(range(index + 1, index + 1 + count)),
                      patch=patch, after=digest)
    return result
