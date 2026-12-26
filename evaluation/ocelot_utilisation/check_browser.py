"""Exercise Substrate Studio through Chromium against a local wasm-pack build."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import Page, expect, sync_playwright


DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "runners/wasm"


def active(page: Page, mode: str) -> None:
    expect(page.locator("#stat-status")).to_have_text(f"Active ({mode})")
    for field, value in (("nodes", 3), ("edges", 2), ("rules", 5), ("ticks", 0)):
        expect(page.locator(f"#stat-{field}")).to_have_text(str(value))


def edit_graph(page: Page, mode: str) -> dict:
    active(page, mode)
    assert page.locator("#btn-test-tools").is_enabled() == (mode == "Main")
    page.click("[data-tab=terms]")
    term = {"type": "Times", "items": [{"type": "Lit", "value": n} for n in (6, 7)]}
    page.fill("#in-term-json", json.dumps(term))
    page.click("#btn-eval-term")
    expect(page.locator("#term-result-box")).to_have_text("Result: 42")

    page.click("[data-tab=graph]")
    page.fill("#in-node-type", "Word")
    page.fill("#in-node-attrs", '{"name":"sample"}')
    page.click("#btn-add-node")
    expect(page.locator("#stat-nodes")).to_have_text("4")
    page.fill("#in-edge-src", "0")
    page.fill("#in-edge-type", "has_word")
    page.fill("#in-edge-tgt", "3")
    page.click("#btn-add-edge")
    expect(page.locator("#stat-edges")).to_have_text("3")
    page.click("[data-tab=rules]")
    rule = {
        "name": "mark_sample",
        "match_type": "Word",
        "match": [],
        "effects": [["add_node", "b", "BeliefNode", {"confidence": 0.95}]],
    }
    page.fill("#in-rule-json", json.dumps(rule))
    page.click("#btn-add-rule")
    expect(page.locator("#stat-rules")).to_have_text("6")
    expect(page.locator("#rules-list b")).to_have_text("6")
    page.click("#btn-single-tick")
    expect(page.locator("#stat-ticks")).to_have_text("1")
    page.click("[data-tab=graph]")
    with page.expect_download() as download:
        page.click("#btn-export-snapshot")
    snapshot = json.loads(download.value.path().read_bytes())
    assert any(n["attrs"].get("name") == "sample" for n in snapshot["nodes"])
    assert any(e["tgt"] == 3 and e["type"] == "has_word" for e in snapshot["edges"])
    assert any(n["type"] == "BeliefNode" for n in snapshot["nodes"])
    page.click("[data-tab=telemetry]")
    expect(page.locator("#telemetry-content")).to_contain_text("nodes_inserted_by_type")
    assert json.loads(page.inner_text("#telemetry-content"))["nodes_inserted_by_type"]["Word"] == 2
    page.click("[data-tab=experiments]")
    return snapshot


def check(page: Page, url: str) -> None:
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
    page.goto(url + "/web/index.html")
    main = edit_graph(page, "Main")
    page.click("#mode-worker")
    worker = edit_graph(page, "Worker")
    assert worker == main
    page.select_option("#exp-select", "counterfactual")
    expect(page.locator("#stat-rules")).to_have_text("3")
    page.click("#btn-toggle-loop")
    page.wait_for_function("Number(document.querySelector('#stat-ticks').textContent) >= 2")
    page.select_option("#exp-select", "bouba_kiki")
    active(page, "Worker")
    expect(page.locator("#btn-toggle-loop")).to_contain_text("Run Loop")
    page.click("#mode-main")
    active(page, "Main")
    assert not page.workers
    assert not errors, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    root = parser.parse_args().root.resolve()
    if not (root / "pkg/substrate_wasm_bg.wasm").is_file():
        parser.error("Build runners/wasm/pkg using the web target first")
    handler = partial(SimpleHTTPRequestHandler, directory=root)
    with sync_playwright() as pw, ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        browser = pw.chromium.launch(executable_path=os.environ.get("OZMA_CHROMIUM"))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            page = browser.new_page(viewport={"width": 1512, "height": 1000})
            page.set_default_timeout(10000)
            check(page, f"http://127.0.0.1:{server.server_port}")
            print(f"Chromium {browser.version} passed main and worker graph checks")
        finally:
            browser.close()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
