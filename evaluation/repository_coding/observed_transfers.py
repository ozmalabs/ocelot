"""Teach a callback edit, then grade location questions against fresh local executions."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

from substrate.world_adapter import WorldAdapter
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

UNITS = {"js": "arrow_function/*", "py": "lambda/*"}


def wrapper(language, arg, fn, flag=None):
    inputs = arg + (", " + flag if flag else "")
    call = f"{fn}({inputs})"
    if language == "py":
        return f"lambda {inputs}: {call}"
    return f"({inputs}) => {call}" if flag else f"{arg} => {call}"


def teach(agent, language, unit):
    prior = None
    for i, (x, f, v) in enumerate([("s", "fetch", "limit"), ("input", "post", "tag")]):
        prefix = "init(" if not i else ("const fn = " if language == "js" else "fn = ")
        suffix = ("" if i else ")") + (";" if language == "js" else "") + "\n"
        before = prefix + wrapper(language, x, f) + suffix
        after = prefix + wrapper(language, x, f, v) + suffix
        result = agent.preview_working_edits("training." + language, after, parent=before,
                                             lesson_id=prior, unit=unit if prior is None else None,
                                             instruction=f"carry {v} into {f}")
        if not result["lesson_ids"]:
            break
        prior, = result["lesson_ids"]
    return dict(unit=result.get("unit"), status=result["pattern"])


def execute(language, source, driver):
    # Only called with generated fixtures. Predicted code must match
    # known fixture bytes before it can be sent to either interpreter.
    command = ["node", "-"] if language == "js" else [sys.executable, "-I", "-S", "-"]
    result = subprocess.run(command, input=source + driver, text=True, capture_output=True,
                            check=True, timeout=10)
    return json.loads(result.stdout)


def checked(path, source, driver, reply, expected, before):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / path
        p.write_bytes(source.encode())
        for flags in ([], ["-R"]):
            subprocess.run(["git", "apply", "--no-index", *flags, "-"], input=reply["patch"].encode(),
                           cwd=tmp, timeout=10, check=True)
            contents = p.read_bytes().decode()
            if not flags:
                if contents != expected:
                    return None
                new = execute(p.suffix[1:], contents, driver)
            else:
                require(contents == source and execute(p.suffix[1:], contents, driver) == before,
                        "reverting did not restore the observed loss")
        return new


def evidence(path, source, runs):
    return dict(sources={path: hashlib.sha256(source.encode()).hexdigest()}, runs=runs)


def fixture(language, n, loss):
    rng = random.Random(f"{language}/{n}/{loss}")
    order = list(range(n))
    rng.shuffle(order)
    fault = order[loss]
    flag, fn = f"signal{loss}", f"relay{n}"
    value = [True, "pending", 33][(loss + n) % 3]
    names = [f"handler{k}" for k in range(n)]
    control = ", ".join(name for k, name in enumerate(names) if k != fault)

    def program(changes):
        edit = [wrapper(language, f"arg{k}", fn, flag if k in changes else None) for k in range(n)]
        if language == "js":
            return "".join(f"const {name} = {expr};\n" for name, expr in zip(names, edit, strict=True))
        return "".join(f"{name} = {expr}\n" for name, expr in zip(names, edit, strict=True))

    calls = ", ".join(names[i] for i in order)
    if language == "js":
        driver = f"""
function {fn}(packet, mark = packet.defaultMark) {{ return mark }}
let state = {json.dumps(value)}, readings = [];
for (const stage of [{calls}]) {{
  state = stage({{defaultMark: stage === {names[fault]} ? false : state}}, state);
  readings.push(state);
}}
console.log(JSON.stringify([readings, [{control}].map(f => f({{defaultMark: false}}, true))]))
"""
    else:
        driver = f"""
import json
def {fn}(packet, *values):
    return values[0] if values else packet['default']
def deliver(f, packet, mark):
    return f(packet, mark) if f.__code__.co_argcount == 2 else f(packet)
state, readings = {value!r}, []
for stage in [{calls}]:
    state = deliver(stage, dict(default=False if stage is {names[fault]} else state), state)
    readings.append(state)
print(json.dumps([readings, [deliver(f, dict(default=False), True) for f in [{control}]]]))
"""
    return (program([]), program([fault]), program(order), driver, order,
            value, f"carry {flag} into {fn}")


def trial(agent, language, n, loss):
    source, expected, all_changed, driver, order, value, cue = fixture(language, n, loss)
    path = "packet." + language
    before = execute(language, source, driver)
    require(before == [[value] * loss + [False] * (n - loss), [False] * (n - 1)], "inconsistent fixture")
    control = execute(language, all_changed, driver)
    require(control == [[value] * n, [True] * (n - 1)], "weak control")
    args = dict(path=path, working=source, instruction=cue)
    first = agent.preview_working_edits(**args)
    steps = [dict(site=str(i + 1)) for i in order]
    reply = first
    questions = []
    point = n - 1
    for _ in range(n):
        require(0 <= point < n and "actual" not in steps[point], "repeated or invalid question")
        steps[point].update(actual=before[0][point], expected=value)
        reply = agent.preview_working_edits(**args, observations=evidence(
            path, source, [dict(name="transfer", steps=steps)]))
        if not reply["questions"] or "step" not in reply["questions"][0]:
            break
        question, = reply["questions"]
        point = question["step"] - 1
        require(question["line"] == order[point] + 1 and not reply["patch"], "incorrect question address")
        questions.append(point)
    result = checked(path, source, driver, reply, expected, before) if reply["patch"] else None
    return dict(status="withheld" if not reply["patch"] else
                "correct" if result == [[value] * n, [False] * (n - 1)] else "wrong",
                unaided=bool(first["patch"]), questions=questions,
                finding=(reply.get("finding") or {}).get("status"), preview=digest(reply["patch"]))


NOTICE = """function poll(render) {
  function hide(busy = false) { render([], busy); }
  function load() {
    if (offline) hide();
    try { fetchPage(); } catch (error) { hide(error.status === 429); }
  }
  load();
}
function layout() {
  const cards = make("ul"), hint = make("p");
  const render = (items, busy = false) => {
    cards.hidden = items.length === 0;
    hint.textContent = busy ? "Try again." : "";
    decorate(items);
  };
  frame.append(cards, hint);
  poll(items => render(items));
  legacy(rows => render(rows));
}
"""
BROWSER = """
let offline = false, response, messages = [], current;
const frame = {append(cards, hint) { current = hint; }};
function fetchPage() { throw {status: response}; }
function make() { return {} }
function decorate() { messages.push(current.textContent) }
function legacy(draw) { draw([], true) }
for (response of [429, 404]) layout();
console.log(JSON.stringify(messages));
"""


CALLERS = ["poll 429", "legacy 429", "poll 404", "legacy 404"]
WANTED = ["Try again.", "", "", ""]


def notice_edit(agent, mode, before):
    path = "page.js"
    steps = ["poll(", "legacy("]
    marks = [next(str(i) for i, text in enumerate(NOTICE.splitlines(), 1) if text.strip().startswith(k))
             for k in steps]
    if mode == "both":
        return agent.preview_working_edits(path, NOTICE, instruction="carry busy into render", target_sites=marks)
    if mode == "misattributed":
        marks.reverse()
    runs = [dict(name=k, steps=[dict(site=site, actual=actual, expected=expected)])
            for k, site, actual, expected in zip(CALLERS[:2], marks, before[:2], WANTED[:2], strict=True)]
    return agent.preview_working_edits(path, NOTICE, instruction="carry busy into render",
                                       observations=evidence(path, NOTICE, runs))


def expected_notice(mode):
    expected = NOTICE
    for arg in {"misattributed": ["rows"], "both": ["rows", "items"], "notice": ["items"]}[mode]:
        expected = expected.replace(wrapper("js", arg, "render"), wrapper("js", arg, "render", "busy"))
    return expected


def notice(agent, misleading):
    before = execute("js", NOTICE, BROWSER)
    require(before == [""] * 4, "unexpected notice")
    mode = "misattributed" if misleading else "notice"
    reply = notice_edit(agent, mode, before)
    actual = checked("page.js", NOTICE, BROWSER, reply, expected_notice(mode), before) if reply["patch"] else None
    return dict(finding=(reply.get("finding") or {}).get("status"), changed=reply["changed"], readings=actual,
                correct=actual == WANTED)


def exercise(language, unit):
    with tempfile.TemporaryDirectory() as tmp:
        session = Path(tmp) / "taught"
        with closing(WorldAdapter(seeds=())) as agent:
            lesson = teach(agent, language, unit)
            agent.save(session)
        summary, outcomes = Counter(), []
        for n in range(2, 9):
            for loss in range(n):
                with closing(WorldAdapter.load(session)) as agent:
                    record = trial(agent, language, n, loss)
                summary[record["status"]] += 1
                summary["unaided"] += int(record["unaided"])
                summary["questions"] += len(record["questions"])
                summary["controls"] += n - 1
                outcomes.append(record)
        report = dict(lesson=lesson, totals=summary, trials=digest(outcomes))
        if language == "js":
            for key, misleading in [("notice", False), ("misattributed", True)]:
                with closing(WorldAdapter.load(session)) as agent:
                    report[key] = notice(agent, misleading)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = {}
    for language, unit in UNITS.items():
        data[language] = {}
        for mode, selection in [("auto", "auto"), ("explicit", unit)]:
            result = data[language][mode] = exercise(language, selection)
            print(language, mode, dict(result["totals"]), flush=True)
    print(write(args.output, data))


if __name__ == "__main__":
    main()
