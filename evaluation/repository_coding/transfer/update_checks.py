"""Apply the two supervised proposals and run independent sibling checks."""
import argparse
import json
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, unittest_checks
from ..repair.fixtures import apply, write
from ..run import environment, execute, require, unpack
from . import grade, studio, supervision, updates
from .inputs import digest, methods, version


FIRST = supervision.REPORTS / "update-first.json"
CONTROL = Path(__file__).with_name("drag_effects.mjs")
FIREFOX = ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24 +extension GLX", "node"]
OUTPUTS = {"answer_sha256", "patch_sha256", "status", "reason", "trials"}


def browser_environment(root):
    env = environment(root)
    # Mesa can recreate shader caches while the temporary home is being removed.
    env.update(STUDIO_TEST_GL="1", LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2", MOZ_ENABLE_WAYLAND="0",
               MESA_SHADER_CACHE_DISABLE="true")
    return env


def inputs(row):
    return {k: v for k, v in row.items() if k not in OUTPUTS}


def sdk(repo, selected, files, answer):
    revision = grade.patch(files, answer)
    with tempfile.TemporaryDirectory() as tmp:
        checks = supervision.sdk_files(repo, selected, Path(tmp))
        names = [name for f in checks for name in methods(f.name, f.read_text(encoding="utf-8"))]
        require(len(names) == 22, "unexpected SDK inventory")
        with unittest_checks(files, names, test_files=checks, python_root="python") as observer:
            def measure(change):
                result = observer.measure(change)
                require("invalid" not in result and sorted(result["passed"] + result["failed"]) == sorted(names),
                        "incomplete SDK checks")
                return {n: n in result["passed"] for n in names}

            parent, proposed = measure(None), measure(revision)
            result = grade.outcome(parent, proposed, supervision.PUBLIC)
            require([n for n in names if not parent[n]] == supervision.PUBLIC[:1] and result["all_passed"],
                    "expected a single missing exception and no regressions")
            result.update(suite_sha256=observer.suite_sha256, methods=len(names))
    return result


def additional(root, env):
    script = root / "graph/tests" / CONTROL.name
    script.write_bytes(CONTROL.read_bytes())
    _, log = execute(root / "graph", env, [*FIREFOX, "tests/" + CONTROL.name])
    return json.loads(log.strip().splitlines()[-1])


def withdraw(root, env, proposed):
    """Check the manual edit, repeated movement and replacement separately."""
    removed = {}
    for name, target, replacement in [
        ("always_restore", "if(field.value===drag.pin[axis].toFixed(4))", ""),
        ("recapture_on_move", "drag.fields??=", "drag.fields="),
        ("keep_detached", "if(drag?.pin && !landmarks.includes(drag.pin))drag=undefined;", ""),
    ]:
        require(proposed.count(target) == 1, "missing rollback control")
        (root / studio.HANDLER).write_bytes(proposed.replace(target, replacement).encode())
        removed[name] = additional(root, env)
    (root / studio.HANDLER).write_bytes(proposed.encode())
    return removed


def studio_checks(repo, selected, files, answer):
    path = studio.HANDLER
    proposal, = answer["revisions"]
    proposed = proposal["updated"]
    require(answer["patch"].startswith(f"--- a/{path}\n+++ b/{path}\n") and "\ndiff --git " not in answer["patch"]
            and answer["patch"].count("\n--- a/") == 0, "out-of-scope diff")
    again = coding.propose("In matching file\n" + supervision.instructions(), {path: proposed})
    require(again["status"] == "already_satisfied" and not again["patch"], "second application changed the file")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = browser_environment(root)
        unpack(repo, root, selected["parent"], ["graph"])
        unpack(repo, root, selected["id"], [studio.BROWSER])
        require((root / path).read_bytes() == files[path].encode(), "wrong Studio parent")
        test = version(repo, selected["id"], studio.BROWSER).encode()
        require((root / studio.BROWSER).read_bytes() == test and b"if(requireGL&&width===1440)" in test,
                "wrong browser test")
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])
        code, log = execute(root / "graph", env, [*FIREFOX, "tests/browser.mjs"], allow_failure=True)
        require(code and "AssertionError" in log and "browser.mjs:175:" in log and "deepStrictEqual" in log,
                log[-1600:])
        parent = additional(root, env)
        require(parent == dict(edited=True, restored=False, detached=False), f"unexpected parent {parent}")
        print("Reproduced the parent cancellation and replacement failures", flush=True)
        apply(root, f"diff --git a/{path} b/{path}\n" + answer["patch"], "graph")
        require((root / path).read_bytes() == proposed.encode() and (root / studio.BROWSER).read_bytes() == test,
                "changed test or unapplied Studio edit")
        passed = studio.browser_outcomes(*execute(root / "graph", env, [*FIREFOX, "tests/browser.mjs"]))
        units = studio.unit_checks(root, env)
        observed = additional(root, env)
        require(observed == dict.fromkeys(parent, True), f"missing one of three effects {observed}")
        print("Applied proposal passed Firefox WebGL and Node checks", units, flush=True)
        removed = withdraw(root, env, proposed)
        for key, field in zip(("always_restore", "recapture_on_move", "keep_detached"),
                              ("edited", "restored", "detached"), strict=True):
            require(removed[key] == {**observed, field: False}, str(removed))
        return dict(browser_sha256=sha(test), controls_sha256=sha(CONTROL.read_bytes()),
                    parent_cancellation_failed=True, webgl=passed, **units, second=again["status"],
                    parent=parent, proposal=observed, withdrawn=removed)


def evaluate(root, source):
    first = json.loads(FIRST.read_bytes())
    updated = json.loads(source.read_bytes())
    require(first["schema"] == updated["schema"] == "ocelot.transfer.supervision.v1", "wrong response format")
    require(first["review_sha256"] == updated["review_sha256"] == sha(supervision.REVIEW.read_bytes()),
            "different selection")
    require(updated["engine_sha256"] == sha(coding._ENGINE.read_bytes()), "use the editor that made the proposal")
    selected = json.loads(supervision.REVIEW.read_bytes())["selected"]
    require(first["results"].keys() == updated["results"].keys() == selected.keys(), "different cases")
    results = {}
    for project, spec in selected.items():
        row = updated["results"][project]
        baseline = first["results"][project]
        require(inputs(row) == inputs(baseline), "different supervised input")
        answer = json.loads((source.with_suffix(".private") / (project + ".json")).read_bytes())
        require(row["status"] == answer["status"] == "proposed" and digest(answer) == row["answer_sha256"]
                and row["trials"] == answer.get("trials", 0) and row["reason"] == answer.get("reason")
                and row["patch_sha256"] == sha(answer["patch"].encode()), "different answer")
        repo = root / project
        files = updates.snapshot(repo, spec)
        require(row["parent"] == spec["parent"] and row["revision"] == spec["id"]
                and row["files"] == len(files), "changed history")
        require(row["corpus_sha256"] == answer["corpus_sha256"] == corpus_id(files), "changed parent corpus")
        revision, = answer["revisions"]
        path, = spec["source"]
        require(revision["path"] == path and revision["before"] == sha(files[path].encode())
                and revision["after"] == sha(revision["updated"].encode()) and revision["before"] != revision["after"]
                and revision["updated"] == version(repo, spec["id"], path), "production bytes differ")
        checks = sdk if project == "ozma-sdk" else studio_checks
        result = checks(repo, spec, files, answer)
        results[project] = dict(path=path, exact=True, production_sha256=revision["after"], checks=result)
        print(project, "matched the upstream production file", flush=True)
    return dict(schema="ocelot.transfer.update_checks.v1", first_sha256=sha(FIRST.read_bytes()),
                answers_sha256=sha(source.read_bytes()), results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, evaluate(args.siblings, args.answers)))


if __name__ == "__main__":
    main()
