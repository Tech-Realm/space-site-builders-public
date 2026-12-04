#!/usr/bin/env python3
"""Outcome checker for web-development packs (stdlib + Python Playwright).

usage:
  check_page.py <dir-or-url> [--page index.html] [--widths 390,1280] [--out shots/]
                [--expect SELECTOR ...] [--wait-ms 800] [--allow-console REGEX] [--min-ratio 0]
                [--reduced-motion] [--lighthouse] [--steps steps.json]

What it proves (exit 0 = all green, prints one PASS/FAIL line per assertion):
  - page loads with HTTP 200 from a local static server (dir) or the given URL
  - no console errors and no uncaught page errors
  - no horizontal scroll at every width (document scrollWidth <= viewport width)
  - every --expect selector exists and is visible
  - a full-page screenshot is written per width (non-empty PNG)
  - with --reduced-motion: page still renders with prefers-reduced-motion: reduce
  - with --steps: runs interaction steps per width, a JSON list of
      {"click": SEL} | {"press": "Escape"} | {"expect": SEL} | {"hidden": SEL} | {"js": "expr that must be truthy"}
      | {"scroll": px} | {"wait": ms}; any step may carry "min_width"/"max_width" to apply only at some widths
  - with --lighthouse: runs `npx lighthouse` if available (skipped with a note otherwise)
Install once: pip install playwright && python3 -m playwright install chromium
"""
import argparse
import functools
import http.server
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading


def serve(directory):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    handler = functools.partial(Quiet, directory=directory)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, "http://127.0.0.1:%d/" % httpd.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--page", default="index.html")
    ap.add_argument("--widths", default="390,1280")
    ap.add_argument("--out", default=None)
    ap.add_argument("--expect", action="append", default=[])
    ap.add_argument("--wait-ms", type=int, default=800)
    ap.add_argument("--allow-console", default=None, help="regex of console errors to ignore")
    ap.add_argument("--reduced-motion", action="store_true")
    ap.add_argument("--lighthouse", action="store_true")
    ap.add_argument("--steps", default=None)
    a = ap.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("FAIL playwright not installed: pip install playwright && python3 -m playwright install chromium")
        return 2

    httpd = None
    if re.match(r"^https?://", a.target):
        url = a.target
    else:
        httpd, base = serve(os.path.abspath(a.target))
        url = base + a.page
    out = a.out or os.path.join(os.path.abspath(a.target) if not a.target.startswith("http") else ".", "_shots")
    os.makedirs(out, exist_ok=True)
    steps = []
    if a.steps:
        import json
        with open(a.steps) as f:
            steps = json.load(f)
    allow = re.compile(a.allow_console) if a.allow_console else None
    fails = 0

    def report(ok, msg):
        nonlocal fails
        print(("PASS " if ok else "FAIL ") + msg)
        if not ok:
            fails += 1

    with sync_playwright() as p:
        browser = p.chromium.launch()
        modes = [False] + ([True] if a.reduced_motion else [])
        for reduced in modes:
            for w in [int(x) for x in a.widths.split(",") if x]:
                h = 844 if w < 600 else 900
                ctx = browser.new_context(viewport={"width": w, "height": h},
                                          reduced_motion="reduce" if reduced else "no-preference",
                                          device_scale_factor=1)
                page = ctx.new_page()
                errors = []
                page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
                tag = "%dpx%s" % (w, " reduced-motion" if reduced else "")
                resp = page.goto(url, wait_until="load")
                report(resp is not None and resp.status == 200, "%s loads 200 (%s)" % (tag, resp.status if resp else "no response"))
                page.wait_for_timeout(a.wait_ms)
                sw = page.evaluate("Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0)")
                vw = page.evaluate("window.innerWidth")
                report(sw <= vw, "%s no horizontal scroll (scrollWidth %d <= %d)" % (tag, sw, vw))
                for sel in a.expect:
                    loc = page.locator(sel).first
                    vis = loc.count() > 0 and loc.is_visible()
                    report(vis, "%s visible: %s" % (tag, sel))
                for st in steps:
                    if w < st.get("min_width", 0) or w > st.get("max_width", 10 ** 6):
                        continue
                    try:
                        if "click" in st:
                            page.locator(st["click"]).first.click()
                            page.wait_for_timeout(st.get("settle", 350))
                            print("     step click %s" % st["click"])
                        elif "press" in st:
                            page.keyboard.press(st["press"])
                            page.wait_for_timeout(st.get("settle", 350))
                            print("     step press %s" % st["press"])
                        elif "scroll" in st:
                            page.evaluate("window.scrollTo(0, %d)" % int(st["scroll"]))
                            page.wait_for_timeout(st.get("settle", 600))
                            print("     step scroll %s" % st["scroll"])
                        elif "wait" in st:
                            page.wait_for_timeout(int(st["wait"]))
                        elif "expect" in st:
                            loc = page.locator(st["expect"]).first
                            report(loc.count() > 0 and loc.is_visible(), "%s step visible: %s" % (tag, st["expect"]))
                        elif "hidden" in st:
                            loc = page.locator(st["hidden"]).first
                            report(loc.count() == 0 or not loc.is_visible(), "%s step hidden: %s" % (tag, st["hidden"]))
                        elif "js" in st:
                            report(bool(page.evaluate(st["js"])), "%s step js: %s" % (tag, st.get("name", st["js"])))
                    except Exception as e:  # noqa: BLE001
                        report(False, "%s step %s raised %s" % (tag, st, str(e).splitlines()[0]))
                errs = [e for e in errors if not (allow and allow.search(e))]
                report(not errs, "%s no console errors%s" % (tag, (": " + " | ".join(errs[:3])) if errs else ""))
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(400)
                shot = os.path.join(out, "shot-%d%s.png" % (w, "-rm" if reduced else ""))
                page.screenshot(path=shot, full_page=True)
                report(os.path.getsize(shot) > 1000, "%s screenshot %s" % (tag, shot))
                ctx.close()
        browser.close()

    if a.lighthouse:
        if shutil.which("npx") and subprocess.run(["npx", "--no-install", "lighthouse", "--version"], capture_output=True).returncode == 0:
            r = subprocess.run(["npx", "--no-install", "lighthouse", url, "--quiet", "--chrome-flags=--headless",
                                "--only-categories=performance,accessibility,best-practices",
                                "--output=json", "--output-path=" + os.path.join(out, "lighthouse.json")])
            report(r.returncode == 0, "lighthouse report written")
        else:
            print("SKIP lighthouse not installed (npm i -g lighthouse to enable)")
    if httpd:
        httpd.shutdown()
    print("RESULT %s (%d failure(s))" % ("OK" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
