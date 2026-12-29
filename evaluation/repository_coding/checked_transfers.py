"""Check a wrongly identified caller, a broad edit and a corrected attribution."""
import argparse
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .observed_transfers import (
    BROWSER, CALLERS, NOTICE, WANTED, checked, execute, expected_notice, notice_edit, teach,
)
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


def report(source, messages):
    rows = [(name, seen == want) for name, seen, want in zip(CALLERS, messages, WANTED, strict=True)]
    return dict(sources={"page.js": sha256(source.encode()).hexdigest()},
                suite_sha256=digest([BROWSER, CALLERS, WANTED]),
                passed=[k for k, ok in rows if ok], failed=[k for k, ok in rows if not ok])


def exercise(folder):
    original = execute("js", NOTICE, BROWSER)
    require(original == [""] * 4, "unexpected baseline")
    session = folder / "taught"
    with closing(WorldAdapter(seeds=())) as agent:
        lesson = teach(agent, "js", "auto")
        agent.save(session)
    trials = []
    for mode, verdict in [("misattributed", "regressed"), ("both", "regressed"), ("notice", "improved")]:
        with closing(WorldAdapter.load(session)) as agent:
            edit = notice_edit(agent, mode, original)
            require(edit["patch"], f"missing {mode} proposal")
            expected = expected_notice(mode)
            after = checked("page.js", NOTICE, BROWSER, edit, expected, original)
            require(after is not None, "proposal differed from the known fixture")
            evidence = dict(parent=report(NOTICE, original), candidate=report(expected, after))
            result = agent.record_code_checks(edit["request_id"], **evidence)
            require(result["status"] == verdict, f"wrong verdict on {mode}")
            session = folder / mode
            agent.save(session)
        with closing(WorldAdapter.load(session)) as agent:
            require(agent.record_code_checks(edit["request_id"], **evidence) == result, "lost comparison")
            retry = notice_edit(agent, mode, original)
            if verdict == "improved":
                require(retry["patch"] == edit["patch"] and after == WANTED, "lost corrected edit")
            else:
                require(not retry["patch"] and retry["refutations"][0]["comparison_id"] == result["comparison_id"],
                        "repeated a failed patch")
        trials.append(dict(mode=mode, lines=edit["changed"], observations=evidence, messages=after,
                           result=result, retry=retry["pattern"], restored=True))
    return dict(lesson=lesson, required=WANTED, original=original, trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        print(write(args.output, exercise(Path(folder))))


if __name__ == "__main__":
    main()
