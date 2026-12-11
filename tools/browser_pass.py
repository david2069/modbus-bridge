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


def open_tab(pg, tab: str) -> None:
    """Open ``tab`` as a person would: its button in the sidebar or the bottom bar, or More
    and then the button in the sheet (#82)."""
    shown = pg.locator(f"nav [data-tab={tab}]:visible")
    if shown.count():
        shown.first.click()
        return
    pg.locator("#more").click()
    pg.locator(f"#more-tabs [data-tab={tab}]").click()


def nav_state(pg) -> dict:
    return pg.evaluate(
        """() => {
          const shown = (s) => { const e = document.querySelector(s);
                                 return !!e && e.getClientRects().length > 0; };
          return {sidebar: shown('.sidebar'), bar: shown('#bottom-nav'),
                  slots: document.querySelectorAll('#bottom-nav button').length,
                  more: shown('#more'),
                  scroll: document.documentElement.scrollWidth};
        }"""
    )


def check_layouts(b, url: str, token: str, check) -> None:
    """The sidebar or the bottom bar at the widths around the switch (#82): up to 699 px
    is a phone, as both sibling bridges; 360 px is too narrow for every tab, so More opens
    the rest; and the Navigation setting overrides the width."""
    for w, want_bar, want_more in (
        (360, True, True),
        (699, True, False),
        (700, False, False),
        (800, False, False),
    ):
        ctx = b.new_context(viewport={"width": w, "height": 800}, timezone_id="UTC")
        if token:
            ctx.add_init_script(f"sessionStorage.setItem({KEY!r}, {token!r})")
        pg = ctx.new_page()
        pg.goto(url)
        pg.wait_for_selector("#panel > *")
        s = nav_state(pg)
        check(
            f"{w} px: {'bottom bar' if want_bar else 'sidebar'}",
            s["bar"] == want_bar and s["sidebar"] != want_bar and s["more"] == want_more,
            json.dumps(s),
        )
        check(f"{w} px: no sideways scroll", s["scroll"] <= w, f"page {s['scroll']} px")
        if want_more:
            open_tab(pg, "settings")
            picked = pg.evaluate(
                "() => [document.querySelector('nav.side [data-tab=settings]')"
                ".getAttribute('aria-selected'), document.querySelector('#more')"
                ".classList.contains('holds-current'), document.querySelector('#more-sheet')"
                ".classList.contains('open')]"
            )
            check(f"{w} px: More opens a tab and closes", picked == ["true", True, False], picked)
        if w == 800:
            open_tab(pg, "settings")
            pg.locator("#nav-layout").select_option("bottom")
            forced = nav_state(pg)["bar"]
            pg.reload()
            pg.wait_for_selector("#panel > *")
            kept = nav_state(pg)["bar"]
            open_tab(pg, "settings")
            pg.locator("#nav-layout").select_option("auto")
            back = nav_state(pg)
            check(
                "Navigation: Bottom bar only is kept, Auto goes back",
                forced and kept and not back["bar"] and back["sidebar"],
                f"forced {forced}, after reload {kept}, auto {back['bar']}",
            )
        ctx.close()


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
                open_tab(pg, tab)
                time.sleep(2.5)
                pg.screenshot(path=str(shots / f"{name}-{tab}.png"), full_page=True)
                state = pg.evaluate(
                    """t => ({
                      selected: document.querySelector(`nav.side [data-tab=${t}]`)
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
            if name == "desktop":
                check_layouts(b, url, token, check)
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
