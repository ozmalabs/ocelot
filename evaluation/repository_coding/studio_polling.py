"""Try the Studio reader and writer together on a trusted checkout in disposable copies."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .guided_ozma import cli, original
from .guided_studio import BROWSER, REVISION, study, write
from .run import environment, execute, require, unpack
from .studio_updates import browser, previews

READER = "graph/multi-live.mjs"
MISMATCH = "info.ino !== opened.ino || info.dev !== opened.dev"


def examples(after):
    # The teacher supplies the distinction and both error labels.
    lines = []
    for i, (item, err) in enumerate([("state || busy", "UploadError"), ("stale || late() || changed", "ReportError")]):
        condition = f"if ({item} || {MISMATCH}) throw {err}('unavailable');"
        if after:
            condition = f"if ({item}) throw {err}('unavailable');\n    if ({MISMATCH}) throw {err}('changed');"
        lines.append(f"function f{i}() " + "{\n  try {\n    " + condition + "\n  } catch (ex) { stop(ex); }\n}\n")
    return "".join(lines)


def propose(work, state, source):
    before, after = examples(False), examples(True)
    original(work, {"show.mjs": before, READER: source})
    (work / "show.mjs").write_text(after)
    taught = cli(work, "--file", "show.mjs", "--within", "--learn-edits", "--save-session", state)
    lesson, = taught["lesson_ids"]
    args = ("--file", READER, "--load-session", state, "--recall-edits", lesson, "--within")
    offer = cli(work, *args)
    require(not taught["patch"] and not offer["patch"], "unexpected unconfirmed change")
    window, = offer["windows"]
    selected = f"{window['line']}:{window['column']}"
    ans = cli(work, *args, "--target-site", selected)
    require((work / READER).read_text() == source, "preview wrote to the input")
    actual = study.apply(dict(path=READER, working=source), ans)
    old = f" || {MISMATCH}) throw Error('unavailable');"
    new = f") throw Error('unavailable');\n      if ({MISMATCH}) throw Error('changed');"
    require(source.count(old) == 1 and actual == source.replace(old, new), "check the proposed reader")
    (work / READER).write_text(actual)
    again = cli(work, *args)
    require(not again["patch"] and not again["windows"], "repeated reader change")
    report = dict(source=study.sha(source.encode()), examples=len(taught["given_sites"]),
                  bytes=len((before + after).encode()), unit=taught["unit"], offered=window, approved=selected,
                  after=study.sha(actual.encode()), repeated=again["windows"])
    return actual, report


def controlled(studio, readers, full):
    # Run the original 256-worker test on its own, retaining source
    # locations. Only the timing of rename relative to a poll changes.
    lines = full.splitlines(True)
    require("const next" in lines[17] and "mkdtemp" in lines[514] and "2 observations" in lines[532],
            "check the pinned browser fixture")
    script = "".join(lines[:18]) + "\n" * (514 - 18) + "".join(lines[514:539])
    script += "} finally { await browser.close(); app.close(); }\n"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = environment(root)
        unpack(studio, root, REVISION, ["graph"])
        graph = root / "graph"
        execute(graph, env, ["tsc", "-p", "tsconfig.json"])
        (root / BROWSER).write_text(script)
        (graph / "publish.mjs").write_bytes(Path(__file__).with_name("studio_poll.mjs").read_bytes())
        results = {}
        for name, code in readers.items():
            (root / READER).write_text(code)
            execute(graph, env, ["node", "--test", "tests/multi-live.test.mjs"])
            outcomes = {}
            for timing in ("before", "between", "after"):
                rc, log = execute(graph, dict(env, ORDER=timing),
                                  ["node", "--import", "./publish.mjs", "tests/browser.mjs"], allow_failure=True)
                require(log.count(f"Publish {timing}\n") == 1, log[-1000:])
                if name == "original" and timing == "between":
                    require(rc and BROWSER + ":533:" in log and "actual: ''" in log and "/2 observations/" in log,
                            log[-1000:])
                    outcomes[timing] = "empty trend at 533"
                else:
                    require(not rc and "256 fixture workers, synchronized update and invalidation passed" in log,
                            log[-1000:])
                    outcomes[timing] = "passed"
            print(name, outcomes, flush=True)
            results[name] = dict(recovery="passed", publication=outcomes)
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="run trusted Node tests and browser workflows")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = study.version(args.studio, REVISION, READER)
        updated, reader = propose(root / "reader", root / "saved", source)
        writer, parent, partial, full = previews(args.studio, root)
        require(writer["exact"], "check the proposed writer")
        result = dict(reader=reader, writer=writer)
        if args.check:
            result["order"] = controlled(args.studio, dict(original=source, updated=updated), full)
            result["checks"] = browser(args.studio, parent, partial, full, reader=updated)
    print(write(args.report, result))


if __name__ == "__main__":
    main()
