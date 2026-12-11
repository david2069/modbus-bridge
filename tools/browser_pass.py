#!/usr/bin/env python3
"""The browser pass of the release gates (#67): every tab of the web page at desktop and
phone size, with screenshots, console errors and failed requests.

After franklinwh-direct-connect-bridge c78271b ``tools/standalone_acceptance.py``
``browser()`` (MIT): the same two viewports (1440×900 desktop, 390×844 phone with touch),
console and failed-request capture. This bridge has no sign-in page or wizard, so instead it
opens each of the six tabs and checks that it draws and fits the screen.

    browser_pass.py --base http://127.0.0.1:8080 --out results/ [--token-file F]

Needs Playwright (``pip install playwright``) and Google Chrome. Exit 0 when every check
passes. Used by tools/standalone_acceptance.py and tools/haos_acceptance.py.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import install_smoke  # noqa: E402

VIEWPORTS = (("desktop", 1440, 900, False), ("phone", 390, 844, True))
TABS = ("dashboard", "points", "quirks", "ha", "logs", "settings")
KEY = "modbus-bridge-token"  # the page's sessionStorage key (ui/index.html)


def run(base: str, out: pathlib.Path, check, token: str = "") -> None:
    """Open ``base`` + ``ui`` at each viewport and judge every tab; ``check(name, ok, detail)``."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        check("browser pass", False, "Playwright is not installed in this Python")
        return
    shots = out / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    console: list[str] = []
    failed: list[str] = []
    url = base.rstrip("/") + "/ui"
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        for name, w, h, mobile in VIEWPORTS:
            ctx = b.new_context(
                viewport={"width": w, "height": h},
                is_mobile=mobile,
                has_touch=mobile,
                timezone_id="UTC",
            )
            if token:
                ctx.add_init_script(f"sessionStorage.setItem({KEY!r}, {token!r})")
            pg = ctx.new_page()
            pg.set_default_timeout(15000)
            pg.on(
                "console",
                lambda m, n=name: console.append(f"[{n}] {m.text}") if m.type == "error" else None,
            )
            pg.on("pageerror", lambda e, n=name: console.append(f"[{n}] {e}"))
            pg.on(
                "response",
                lambda r, n=name: (
                    failed.append(f"[{n}] {r.status} {r.url}") if r.status >= 400 else None
                ),
            )
            # ERR_ABORTED is the browser cancelling a request (a new page), not a failure.
            pg.on(
                "requestfailed",
                lambda r, n=name: (
                    None
                    if "ERR_ABORTED" in (r.failure or "")
                    else failed.append(f"[{n}] FAILED {r.url} {r.failure}")
                ),
            )
            try:
                pg.goto(url)
                pg.wait_for_function(
                    "document.querySelector('#panel') && document.querySelector('#panel')"
                    ".children.length > 0",
                    timeout=30000,
                )
            except Exception as e:  # noqa: BLE001
                check(f"{name}: the page draws", False, str(e).split("\n")[0][:160])
                ctx.close()
                continue
            time.sleep(3)  # a refresh or two
            for tab in TABS:
                pg.locator(f"nav [data-tab={tab}]").click()
                time.sleep(2.5)
                pg.screenshot(path=str(shots / f"{name}-{tab}.png"), full_page=True)
                state = pg.evaluate(
                    """t => ({
                      selected: document.querySelector(`nav [data-tab=${t}]`)
                        .getAttribute('aria-selected'),
                      children: document.querySelector('#panel').children.length,
                      text: document.querySelector('#panel').innerText.trim().length,
                      scroll: document.documentElement.scrollWidth,
                      width: window.innerWidth})""",
                    tab,
                )
                drawn = state["selected"] == "true" and state["children"] > 0 and state["text"] > 0
                check(f"{name}: {tab} tab draws", drawn, json.dumps(state))
                # Against the viewport set, not innerWidth: on a phone Chrome widens the
                # layout to fit content that is too wide, so innerWidth grows with it.
                check(
                    f"{name}: {tab} tab has no sideways scroll",
                    state["scroll"] <= w,
                    f"page {state['scroll']} px, screen {w} px",
                )
            ctx.close()
        b.close()
    (out / "browser-console.log").write_text("\n".join(console) + "\n")
    (out / "http-failures.log").write_text("\n".join(failed) + "\n")
    check("no browser console errors", not console, "; ".join(console[:3]))
    check("no failed HTTP calls from the page", not failed, "; ".join(failed[:3]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--token-file", default="")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    token = pathlib.Path(a.token_file).read_text().split("\n")[0].strip() if a.token_file else ""
    checks: list[dict] = []

    def check(name, ok, detail=""):
        detail = install_smoke.public(str(detail))
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)

    run(a.base, out, check, token)
    (out / "browser.json").write_text(json.dumps(checks, indent=1))
    return 0 if checks and all(c["ok"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
