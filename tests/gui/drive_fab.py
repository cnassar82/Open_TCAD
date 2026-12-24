#!/usr/bin/env python3
"""Run a shipped example through the Wafer Fab page in a real browser, the way a user does.

    drive_fab.py URL EXAMPLE OUT [--devices a,b] [--workers N] [--hours H] [--channel chrome]

URL is the address the server prints (http://localhost:8765/fab.html#t=...). The script opens the
example with "Examples…", chooses the devices, clicks "▶ Run wafers", waits, reads the Results
table, opens the last structure in the docked Viewer and builds the HTML report. Screenshots, the
results (CSV), the report and a summary (summary.json) go to OUT.

A test of the page and the examples, not a way to run flows: use the Wafer Fab for that.
Exit code: 0 all nodes finished and the page showed no error, 1 otherwise.
"""
import argparse
import json
from pathlib import Path
import sys
import time

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("url")
    p.add_argument("example")
    p.add_argument("out", type=Path)
    p.add_argument("--devices", default="", help="comma-separated device names (default: the example's own)")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--hours", type=float, default=5.5, help="stop the wafers after this many hours and report what finished")
    p.add_argument("--channel", default="chrome", help="installed browser: chrome or msedge")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")     # the page's symbols on a Windows console
    a.out.mkdir(parents=True, exist_ok=True)
    problems, console = [], []
    started = time.monotonic()

    def say(text):
        print(f"[{time.monotonic() - started:7.0f} s] {text}", flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=a.channel, headless=True,
                                     args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
        page = context.new_page()
        page.on("pageerror", lambda e: console.append(f"page error: {e}"))
        page.on("console", lambda m: console.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
        page.on("dialog", lambda d: d.accept())
        page.goto(a.url)
        page.wait_for_selector("#examples")

        def shot(name):
            page.screenshot(path=str(a.out / f"{name}.png"))

        # Examples… → Copy and open (or the copy made before)
        page.click("#examples")
        page.wait_for_selector(".ex-row")
        names = [r.inner_text().split(" · ")[0].strip() for r in page.locator(".ex-row .muted.small").all()]
        if a.example not in names:
            raise SystemExit(f"Examples… does not list {a.example}: {names}")
        page.locator(".ex-row").nth(names.index(a.example)).locator("button.primary").click()
        page.wait_for_function("name => document.getElementById('deck-name').title.includes('/' + name + '/')", arg=a.example)
        page.wait_for_selector("#tree g, #tree rect")
        say(f"opened {page.get_attribute('#deck-name', 'title')}: {page.inner_text('#wafer-count')}")

        # DOE panel: devices and workers
        panel = page.locator("#inspector-body")
        if a.devices:
            want = [d for d in a.devices.split(",") if d]
            section = panel.locator("section, .section").filter(has_text="Devices (mask sets)").first
            chips = section.locator(".chips").first
            for _ in range(60):      # one click at a time: the page draws the panel again after each
                boxes = [(b, b.inner_text().strip().split(" (")[0], b.locator("input").is_checked())
                         for b in chips.locator("label").all()]
                # switch the wanted ones on first: a design needs a device
                wrong = [b for b, name, on in boxes if name in want and not on] + \
                        [b for b, name, on in boxes if name not in want and on]
                if not wrong:
                    break
                wrong[0].click()
                page.wait_for_timeout(700)
            on = [b.inner_text().strip().split(" (")[0] for b in chips.locator("label").all() if b.locator("input").is_checked()]
            if sorted(on) != sorted(want):
                problems.append(f"devices switched on: {on}, wanted {want}")
        workers = panel.locator(".row").filter(has=page.get_by_text("Workers", exact=True)).locator("input")
        workers.fill(str(a.workers))
        workers.press("Tab")
        page.wait_for_timeout(1000)
        panel.get_by_role("button", name="Save design").click()
        page.wait_for_timeout(1000)
        say(f"design: {page.inner_text('#wafer-count')}, {a.workers} workers")
        shot("1-opened")

        # ▶ Run wafers
        if not page.evaluate("document.body.classList.contains('running')"):     # a run started before goes on
            page.click("#run-all")
        try:
            page.wait_for_selector("body.running", timeout=60000)
        except PlaywrightTimeout:
            say("nothing to run: " + (page.inner_text("#toast") if page.query_selector("#toast") else ""))
        last, shown = "", False
        while page.evaluate("document.body.classList.contains('running')"):
            text = page.inner_text("#status-text")
            if text != last:
                say(text)
                last = text
            if not shown and time.monotonic() - started > 60:
                shot("2-running")
                shown = True
            if time.monotonic() - started > a.hours * 3600:
                problems.append(f"stopped after {a.hours} h")
                page.click("#stop-run")
                page.wait_for_function("!document.body.classList.contains('running')", timeout=300000)
                break
            page.wait_for_timeout(2000)
        page.wait_for_timeout(3000)
        run_s = time.monotonic() - started
        say("run ended: " + page.inner_text("#toast"))
        tree = page.evaluate("""async ([path]) => {
            const api = await import('/js/api.js');
            const r = await api.post('fab/open', {path});
            return {nodes: r.tree.nodes.map(n => ({label: n.label, row: n.row, device: n.device || '', status: n.status, passthrough: !!n.passthrough, key: n.key})),
                    wafers: r.tree.wafers.map(w => w.choice), run: r.tree.run, problems: r.tree.problems};
        }""", [page.get_attribute("#deck-name", "title")])
        bad = [n for n in tree["nodes"] if n["status"] != "ok"]
        problems += [f"node {n['label']} (cell {n['row'] + 1}): {n['status']}" for n in bad]
        problems += [f"tree: {t}" for t in tree["problems"]]
        shot("3-finished")

        # Results, with its CSV
        page.click("#view-switch button[data-view=results]")
        try:
            page.wait_for_selector("table.results tbody tr", timeout=600000)
            with page.expect_download() as d:
                page.get_by_role("button", name="Download CSV").click()
            d.value.save_as(a.out / "results.csv")
            shot("4-results")
        except PlaywrightTimeout:
            problems.append("the Results view showed no table: " + page.inner_text("#results-pane")[:300])

        # Viewer: the last structure and the curves of an electrical test
        page.click("#view-switch button[data-view=cells]")
        for kind, selector, name in (("structure", "#tree g.node:not(.elec):not(.pass)", "Show the structure"),
                                     ("curves", "#tree g.node.elec", "Curves")):
            nodes = page.locator(selector)
            if not nodes.count():
                continue
            nodes.last.dispatch_event("click")
            try:
                panel.get_by_role("button", name=name, exact=True).first.click(timeout=20000)
                page.wait_for_timeout(8000)
                shot(f"5-{kind}")
            except PlaywrightTimeout:
                problems.append(f"no {name!r} button on a finished node")

        # 📄 Report: opens a tab, and saves runs/fab/report.html
        with context.expect_page() as popup:
            page.click("#build-report")
        page.wait_for_function("document.getElementById('toast')?.textContent.startsWith('Report built')", timeout=900000)
        say(page.inner_text("#toast"))
        tab = popup.value
        tab.wait_for_load_state()
        (a.out / "report.html").write_text(tab.content(), encoding="utf-8")
        tab.screenshot(path=str(a.out / "6-report.png"))
        headings = tab.locator("h1, h2").count()
        if headings < 3:
            problems.append(f"the report tab shows only {headings} headings")
        browser.close()

    noise = ("favicon",)
    console = [c for c in console if not any(n in c for n in noise)]
    problems += console
    summary = {"example": a.example, "devices": a.devices, "run_seconds": round(run_s), "message": (tree["run"] or {}).get("message"),
               "nodes": tree["nodes"], "wafers": tree["wafers"], "problems": problems}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    say(f"{len(tree['nodes']) - len(bad)} of {len(tree['nodes'])} nodes finished; {len(problems)} problem(s)")
    for text in problems:
        print("  PROBLEM", text)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
