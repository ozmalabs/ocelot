"""Measure trace-guided repair of two deliberate faults in a known SDK revision.

Run only on a trusted checkout. The browser uses local assets with intercepted
HTTP responses. Instrumentation is confined to the probe. The unmodified
upstream test runs separately against each broken and repaired file.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from evaluation.repository_coding import run
from evaluation.repository_coding.run import digest, git, require
from scripts.measure_ocelot_utilisation import native_identity

FAULTS = (
    ("sender", "clearReadings(e.status === 403)", "clearReadings()"),
    ("renderer", "draw([], denied)", "draw([])"),
)
NOTICE = "Access to linked values was denied."


def replace_one(text, before, after):
    require(text.count(before) == 1, f"expected one occurrence of {before!r}")
    return text.replace(before, after)


def instrument(source):
    sender = "function clearReadings(denied = false) {"
    renderer = "const draw = (readings, denied = false) => {"
    body = replace_one(source, sender, sender + "window.flags = [denied === true];")
    return replace_one(body, renderer, renderer +
                       "if (window.flags?.length === 1) window.flags.push(denied === true);")


def probe():
    """Collect the trace in a separate interpreter using the extracted SDK."""
    from ozma_sdk.delivery_intent import compose_workspace
    from playwright.sync_api import sync_playwright

    require(Path(sys.modules[compose_workspace.__module__].__file__).resolve().is_relative_to(
            Path("python/ozma_sdk").resolve()), "unexpected SDK import")
    assets = Path("python/ozma_sdk/delivery_assets")
    body = instrument((assets / "suite.js").read_text())
    source, = json.loads(Path("examples/delivery/project.json").read_bytes())
    source.pop("watchReadings")
    parent, children = compose_workspace(source)
    app = children[0]
    workspace = {key: parent[key] for key in ("id", "title", "application", "intent")}
    workspace.update(selected="overview", surfaces=[
        {"id": item["id"], "title": item["title"]} for item in source["surfaces"]])
    reading = dict(id="budget-total", label="Budget", source=children[1]["id"],
                   type="literal-text", value=None, version=1)
    plan = dict(principal="fixture", revision=app["application"]["revision"], pin="a" * 64,
                app=app, workspace=workspace, readings=[reading])

    def serve(route):
        url = urlsplit(route.request.url)
        if route.request.method != "GET" or url.netloc != "fixture.invalid":
            return route.abort()
        if url.path == "/":
            return route.fulfill(content_type="text/html", body='<div id="app"></div>')
        if url.path == "/state/" + app["id"]:
            return route.fulfill(json={"version": 0, "value": ""})
        if url.path != "/plan":
            return route.abort()
        if parse_qs(url.query).get("view") == ["readings"]:
            requests.append(status)
            return route.fulfill(status=status, json={"error": "diagnostic"})
        return route.fulfill(json=plan)

    observations = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["OZMA_CHROMIUM"])
        for status in (403, 404, 503):
            requests = []
            page = browser.new_page(service_workers="block")
            page.route("**/*", serve)
            page.add_init_script("Object.defineProperty(navigator, 'onLine', {value:true})")
            page.goto("https://fixture.invalid/")
            for name in ("suite", "office"):
                page.add_style_tag(path=assets / f"{name}.css")
            for name in ("offline", "command_bar", "workspace", "review", "writer_ops",
                         "text_anchors", "office"):
                page.add_script_tag(path=assets / f"{name}.js")
            page.add_script_tag(content=body)
            page.wait_for_selector(".oz-paper", timeout=8000)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            page.wait_for_function("window.flags?.length === 2", timeout=8000)
            require(requests == [status], "expected one refresh")
            flags = page.evaluate("window.flags")
            text = page.locator(".oz-readings + [role=status]").text_content(timeout=4000)
            observations.append(dict(status=status, flags=flags, text=text))
            page.close()
        print(json.dumps(dict(observations=observations, chromium=browser.version)))
        browser.close()


def observe(root, env):
    _, out = run.execute(root, env, [sys.executable, str(Path(__file__).resolve()), "--probe"])
    return json.loads(out)


def trial(case, siblings, temp, fault):
    from substrate.world_adapter import WorldAdapter

    stage, original, omission = fault
    path = case["path"]
    root = temp / "work"
    root.mkdir(parents=True)
    env = run.environment(temp)
    reference = run.prepare(case, siblings, root, case["commit"], env)
    broken = replace_one(reference.decode(), original, omission)
    target = root / path
    target.write_bytes(broken.encode())
    suite = root / case["tests"]
    suite_hash = digest(suite.read_bytes())
    trace = observe(root, env)
    parent = run.check(case, root, env, broken.encode(), reference)
    require(parent["failed"], "the original test missed the fault")
    report = dict(notice=NOTICE, source_sha256=digest(broken.encode()),
                  observations=trace["observations"])
    instruction = f"Repair HTTP 403 in refresh from `{json.dumps(report)}`."
    checkpoint = temp / "status.save"
    with closing(WorldAdapter(seeds=())) as world:
        result = world.propose_code_change(instruction, {path: broken})
        require(result["status"] == "proposed", result["reason"])
        revision, = result["revisions"]
        patched = revision["updated"].encode()
        require(revision["path"] == path and patched == reference, "unexpected repair")
        require(target.read_bytes() == broken.encode(), "changed before application")
        target.write_bytes(patched)
        after = observe(root, env)
        for row in after["observations"]:
            hit = row["status"] == 403
            require(row["flags"] == [hit, hit] and row["text"] == (NOTICE if hit else ""),
                    "unexpected behavior after repair")
        candidate = run.check(case, root, env, broken.encode(), reference)
        require(not candidate["failed"] and suite_hash == digest(suite.read_bytes())
                and target.read_bytes() == patched,
                "upstream acceptance failed or changed")
        request = result["request_id"]
        comparison = world.record_code_checks(
            request, parent=dict(parent, sources={path: report["source_sha256"]},
                                 suite_sha256=suite_hash),
            candidate=dict(candidate, sources={path: digest(patched)}, suite_sha256=suite_hash))
        require(comparison["status"] == "improved", "failed to bind improvement")
        world.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as world:
        events = [world.s.node(n)["attrs"] for n in world.s.nodes("CodeStatusPropagation")]
        require(sorted(row["state"] for row in events) == ["argument_present", "missing_argument"]
                and all(row["first_missing_at"] == stage for row in events), "wrong diagnosis")
        again = world.replay_code_change(request, {path: broken})
        require(again["revisions"] == result["revisions"], "replay changed after restart")
        repeat = world.replay_code_change(request, {path: patched.decode()})
        require(repeat["status"] == "already_satisfied" and not repeat["patch"], "second edit")
        stale = world.replay_code_change(request, {path: broken + "\n"})
        require(stale["status"] == "needs_clarification" and not stale["patch"], "stale report")
    return dict(first_missing_at=stage, chromium=trace["chromium"], before=report,
                after=after["observations"], parent=parent, candidate=candidate,
                suite_sha256=suite_hash, restored_sha256=digest(patched), exact=True,
                assessment=comparison["status"], replayed=True, idempotent=True, refused_stale=True)


def measure(siblings):
    engine = native_identity()
    case, = [c for c in json.loads(run.CASES.read_bytes()) if c["case"] == "sdk-denial"]
    with TemporaryDirectory(prefix="oc-repair-") as directory:
        rows = [trial(case, siblings, Path(directory) / fault[0], fault) for fault in FAULTS]
    return {
        "schema": "ocelot.status_repair.v1",
        "scope": "Two injected argument omissions in one known SDK implementation. "
                 "The evaluator supplies the file, handler, expected notice, HTTP status and "
                 "three instrumented observations. No independent ticket credit.",
        "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
        "tracked_changes": bool(git(ROOT, "status", "--porcelain", "--untracked-files=no")),
        "engine": engine, "editor_sha256": digest(coding._ENGINE.read_bytes()),
        "fixture": {k: case[k] for k in ("repo", "commit", "path", "tests")}, "trials": rows,
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["--probe"]:
        probe()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--siblings", type=Path, default=ROOT.parent)
        parser.add_argument("--report", type=Path, required=True)
        args = parser.parse_args()
        report = measure(args.siblings.resolve())
        args.report.write_text(json.dumps(report, indent=2) + "\n")
        print([(t["first_missing_at"], t["assessment"]) for t in report["trials"]])
