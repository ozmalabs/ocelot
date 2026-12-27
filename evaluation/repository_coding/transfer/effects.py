"""Withdraw individual Studio effects and test sensitivity to SDK expectations."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..run import environment, execute, require, unpack
from . import sdk_test as sdk, studio
from .grade import patch
from .inputs import git, methods

BROWSER = Path(__file__).with_name("scene_effects.mjs")


def variations(updated):
    """Revert one aspect of an applied production edit at a time."""
    for name, path, old, new in [
        ("workspace", studio.PAGE,
         "Workspace exports include your preset and camera, plus any scenes, sequence and landmarks. The graph is separate.",
         "Saves views and camera only. No graph data."),
        ("caption", studio.PAGE, ">Add scene</button>", ">Save scene</button>"),
        ("link", studio.PAGE, ' aria-describedby="sceneHelp"', ""),
        ("help", studio.PAGE, "Reloading clears scenes. Export a workspace or world to keep them.", ""),
        ("failure", studio.HANDLER, "Fit the camera before adding a scene.", "Fit the camera before saving."),
        ("success", studio.HANDLER,
         "status('Scene added. Export a workspace or world to keep it before reloading.');", ""),
    ]:
        require(updated[path].count(old) == 1, f"cannot locate {name}")
        yield name, {**updated, path: updated[path].replace(old, new)}


def studio_effects(repo):
    files, _, _, answer, updated = studio.propose(repo)
    parent = {path: files[path] for path in updated}
    removed = dict(variations(updated))
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = environment(root)
        unpack(repo, root, studio.PARENT, ["graph"])
        runner = root / "graph/tests/ocelot_effects.mjs"
        runner.write_bytes(BROWSER.read_bytes())
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])
        for key, sources in (("parent", parent), ("proposal", updated), *removed.items()):
            for path, text in sources.items():
                (root / path).write_bytes(text.encode())
            _, report = execute(root / "graph", env, ["node", "tests/" + runner.name])
            values = json.loads(report)
            expected = {effect: key not in ("parent", effect) for effect in removed}
            require(values == expected, f"{key} effects differ: {values}")
            rows[key] = values
            print("Measured", key, flush=True)
    return dict(parent=studio.PARENT, patch_sha256=sha(answer["patch"].encode()), results=rows,
                plan_sha256=sha(studio.PLAN.read_bytes()), browser_sha256=sha(BROWSER.read_bytes()))


def sdk_variations(plan):
    yield "proposal", plan
    for index, field, wrong in [(0, ".", {"bytes": "previous"}), (1, "complete", False),
                                (1, "targets[-1].outcome", "matched"), (1, "confirmed_bytes", 13),
                                (1, "missing_bytes", 4), (1, "conflicting_bytes", 0)]:
        variant = deepcopy(plan)
        observations = variant["steps"][0]["using"]["checks"][index]["expect"]
        require(observations[field] != wrong, "expectation already changed")
        observations[field] = wrong
        yield "read_bytes" if index == 0 else field, variant


def sdk_effects(repo):
    files = read_commit(repo, sdk.BASE, include_html=True)[1]
    subject = git(repo, "log", "-1", "--format=%s", sdk.REFERENCE).strip()
    rows = {}
    for key, plan in sdk_variations(json.loads(sdk.HERE.read_bytes())):
        instructions = coding.plan_text(plan)
        answer = coding.discover(subject, files, instructions=instructions)
        change = patch(files, answer)
        require(change and change["path"] == sdk.TARGET, f"no test proposed for {key}")
        source = change["updated"]
        added = sdk.one_addition(files[sdk.TARGET], source)
        path = Path(sdk.TARGET).name
        outcomes = sdk.observed(files, {path: source, Path(sdk.SUPPORT).name: files[sdk.SUPPORT]},
                                methods(path, source))
        expected = [] if key == "proposal" else [added]
        require(outcomes["failed"] == expected, f"{key} gave {outcomes}")
        rows[key] = dict(passed=len(outcomes["passed"]), failed=outcomes["failed"],
                         patch_sha256=sha(answer["patch"].encode()))
        print("Measured", key, flush=True)
    require(len({v["patch_sha256"] for v in rows.values()}) == 7, "duplicate changes")
    return dict(parent=sdk.BASE, plan_sha256=sha(sdk.HERE.read_bytes()), results=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    engine = sha(coding._ENGINE.read_bytes())
    results = dict(schema="ocelot.transfer.effects.v1", engine_sha256=engine,
                   sdk=sdk_effects(args.siblings / "ozma-sdk"),
                   studio=studio_effects(args.siblings / "ozmastudio"))
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during replay")
    print(write(args.output, results))


if __name__ == "__main__":
    main()
