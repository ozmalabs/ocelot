"""Preservation checks for two historical tasks that added a standalone suite."""
import json
import os
from pathlib import Path
import subprocess
import sys


def layout():
    from playwright.sync_api import sync_playwright
    script = Path("python/ozma_sdk/delivery_assets/command_bar.js")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["OZMA_CHROMIUM"])
        page = browser.new_page()
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.goto("https://fixture.invalid/")
        page.add_script_tag(path=script)
        page.evaluate("""() => {
            const main = document.querySelector('main');
            window.openLayout = name => main.replaceChildren(ozmaCommandBar.layoutChoice(main, name));
            openLayout('one');
        }""")
        choice = page.get_by_label("Suite layout")
        assert choice.input_value() == "native"
        choice.select_option("office")
        page.evaluate("openLayout('two')")
        assert choice.input_value() == "native"
        page.evaluate("openLayout('one')")
        assert choice.input_value() == "office"
        browser.close()


def projection():
    sample = subprocess.check_output([sys.executable, "scripts/qualify_studio_fleet.py",
                                      "--workers", "8"], timeout=30)
    data = json.loads(sample)
    assert data["active"]["running"] == data["active"]["workers"] == 8
    assert data["finished"]["running"] == 0
    assert not data["samples"] and data["rounds"] == 0
    assert b"fixture-worker-" not in sample


if __name__ == "__main__":
    {"layout-fallback": layout, "projection-metrics": projection}[sys.argv[1]]()
