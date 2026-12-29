"""A guided two-call repair from a known Ozagia revision. Offline evaluation only."""
import argparse
from contextlib import closing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from domains.repository_checks import sha
from substrate.world_adapter import WorldAdapter
from .binding_transfer import TIPS, apply
from .repair.fixtures import write
from .run import environment, execute, git, require, unpack

REVISION = TIPS["ozagia"]
PATH = "src/ozagia/core/project_registry.py"
TEST = "tests/test_project_registry.py"
UNIT = "function_definition.body/*"
CONFIRM = "447:5"
CHECK = "    observe_all()\n"
PLAN = "    items = plan_project_wave("
RETURN = "    return {'items': items,"
EVENTS = """

def test_plan_between_the_two_observations(monkeypatch):
    from ozagia.harness import project_runner
    from ozagia.core.project_registry import preview_project_wave

    events = []
    real = project_runner.plan_project_wave

    def measure(*args, **kwargs):
        events.append("plan")
        return real(*args, **kwargs)

    monkeypatch.setattr(project_runner, "plan_project_wave", measure)
    heads = {"alpha": "a" * 40, "beta": "b" * 40}

    def observe(project):
        events.append(project)
        return heads[project]

    preview_project_wave([_wave_row("beta"), _wave_row("alpha")], heads=heads,
                         dependencies={"alpha": (), "beta": ()}, verified={}, slots=1, observe=observe)
    assert events == ["alpha", "beta", "plan", "alpha", "beta"]
"""


def lesson():
    parent, edited = "", ""
    for target, args in (("one", "x"), ("two", "a, b, limit=2")):
        head = f"def run_{target}(observe_all):\n"
        body = f"    {target} = plan_project_wave({args})\n"
        parent += head + body
        edited += head + CHECK + body + CHECK
    return parent, edited


def fixtures(repository):
    target = git(repository, "show", f"{REVISION}:{PATH}").decode()
    require(target.count("\n" + CHECK) == 2, "changed exercise")
    blank = target.replace("\n" + CHECK, "\n")
    require(blank.count(PLAN) == blank.count(RETURN) == 1, "changed plan")
    return dict(gap=blank, reviewed=target, preceding=blank.replace(PLAN, CHECK + PLAN),
                following=blank.replace(RETURN, CHECK + RETURN), both_before=blank.replace(PLAN, 2 * CHECK + PLAN),
                both_after=blank.replace(RETURN, 2 * CHECK + RETURN))


def observe(session, lesson_id, text, *, within=True, confirm=False):
    sites = [CONFIRM] if confirm else ()
    with closing(WorldAdapter.load(session)) as world:
        out = world.preview_working_edits(PATH, text, within=within, lesson_id=lesson_id, target_sites=sites)
    actual = apply(dict(path=PATH, working=text), out)
    summary = dict(status=out["status"], pattern=out["pattern"], windows=out.get("windows", []),
                   questions=out["questions"], changed=out["changed"], before=out["before"], after=out["after"])
    return summary, actual


def study(session, samples):
    parent, edited = lesson()
    with closing(WorldAdapter(seeds=())) as agent:
        taught = agent.preview_working_edits("show.py", edited, parent=parent, unit=UNIT)
        key, = taught["lesson_ids"]
        agent.save(session)
    teaching = dict(unit=UNIT, method=taught["method"], status=taught["pattern"],
                    bytes=len((parent + edited).encode()), parent=sha(parent.encode()), edited=sha(edited.encode()))
    blank = samples["gap"]
    ordinary, untouched = observe(session, key, blank, within=False)
    ask, requested = observe(session, key, blank)
    require(untouched == requested == blank, "unexpected edit before confirmation")
    given, actual = observe(session, key, blank, confirm=True)
    controls = dict(samples, wrong_name=blank.replace(PLAN, PLAN.replace("plan_project_wave", "read_plan")))
    held = {}
    for name, text in controls.items():
        if name != "gap":
            result, applied = observe(session, key, text, confirm=True)
            held[name] = result["status"]
            require(applied == text, "unwanted change on " + name)
    return dict(teaching=teaching, ordinary=ordinary, within=ask, address=CONFIRM, confirmed=given,
                exact=actual == samples["reviewed"], controls=held)


def check(repository, folder, source):
    # Only the pinned exercise and the five hand-written variants are run.
    # The independent patch application above measures exact equality.
    folder.mkdir()
    unpack(repository, folder, REVISION, ["src/ozagia", TEST])
    env = environment(folder)
    env.update(PYTHONPATH=str(folder / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", OZAGIA_HOME=str(folder / "sandbox"))
    (folder / PATH).write_bytes(source.encode())
    with (folder / TEST).open("a") as f:
        f.write(EVENTS)
    result = folder / "outcomes.xml"
    code, log = execute(folder, env, [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                     "--junitxml", str(result), "--tb=short", TEST], allow_failure=True)
    require(code in (0, 1), log[-1000:])
    tests = list(ElementTree.parse(result).iter("testcase"))
    require(len(tests) == 10 and not any(t.find("error") is not None or t.find("skipped") is not None for t in tests),
            log[-1000:])
    passed = {t.get("name"): t.find("failure") is None for t in tests}
    order = passed.pop("test_plan_between_the_two_observations")
    require(len(passed) == 9 and code == int(not (all(passed.values()) and order)), log[-1000:])
    return dict(source=sha(source.encode()), upstream=sum(passed.values()), order=order)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozagia", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="run trusted pinned variants in temporary directories")
    args = parser.parse_args()
    samples = fixtures(args.ozagia)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        result = dict(revision=REVISION, path=PATH, **study(folder / "session", samples))
        if args.check:
            result["checks"] = {k: check(args.ozagia, folder / k, v) for k, v in samples.items()}
    print(write(args.report, result))


if __name__ == "__main__":
    main()
