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


def open_settings(pg, section: str) -> None:
    """Settings, then one of its sub-tabs (#92)."""
    open_tab(pg, "settings")
    pg.locator(f"#panel .subtabs [data-section={section}]").click()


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
            open_settings(pg, "browser")
            pg.locator("#nav-layout").select_option("bottom")
            forced = nav_state(pg)["bar"]
            pg.reload()
            pg.wait_for_selector("#panel > *")
            kept = nav_state(pg)["bar"]
            open_settings(pg, "browser")
            pg.locator("#nav-layout").select_option("auto")
            back = nav_state(pg)
            check(
                "Navigation: Bottom bar only is kept, Auto goes back",
                forced and kept and not back["bar"] and back["sidebar"],
                f"forced {forced}, after reload {kept}, auto {back['bar']}",
            )
        ctx.close()


def check_sidebar(b, url: str, token: str, check) -> None:
    """The icon rail and the footer (#84): the version from health, the links, Collapse with
    a tip naming each icon, kept after a reload, and Expand."""
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, timezone_id="UTC")
    if token:
        ctx.add_init_script(f"sessionStorage.setItem({KEY!r}, {token!r})")
    pg = ctx.new_page()
    pg.goto(url)
    pg.wait_for_selector("#panel > *")
    pg.wait_for_function("document.querySelector('#version').textContent !== ''")
    health = pg.evaluate("() => fetch('api/v1/health').then(r => r.json())")
    foot = pg.evaluate(
        """() => ({version: document.querySelector('#version').textContent,
                   links: [...document.querySelectorAll('.side-foot .links a')]
                     .map(a => [a.textContent, a.target])})"""
    )
    check(
        "sidebar footer: version and links",
        foot["version"] == f"v{health['version']}"
        and [t for t, _ in foot["links"]] == ["GitHub", "Docs", "Issues"]
        and all(t == "_blank" for _, t in foot["links"]),
        json.dumps(foot),
    )

    def width() -> float:
        return pg.evaluate("() => document.querySelector('.sidebar').getBoundingClientRect().width")

    def labels() -> int:
        return pg.evaluate(
            "() => [...document.querySelectorAll('.sidebar .label')]"
            ".filter(e => e.getClientRects().length).length"
        )

    open_w, open_labels = width(), labels()
    pg.locator("#collapse").click()
    rail_w, rail_labels = width(), labels()
    pg.locator("nav.side [data-tab=logs]").hover()
    tip = pg.evaluate(
        "() => { const t = document.querySelector('#rail-tip');"
        " return t.getClientRects().length ? t.textContent : ''; }"
    )
    pg.reload()
    pg.wait_for_selector("#panel > *")
    kept = width()
    pg.locator("#expand").click()
    back = width()
    check(
        "sidebar: Collapse to icons, tip names them, kept, Expand",
        open_w > 200
        and open_labels == 6
        and rail_w <= 60
        and rail_labels == 0
        and tip == "Logs"
        and kept <= 60
        and back > 200,
        f"open {open_w} px {open_labels} labels, rail {rail_w} px {rail_labels} labels, "
        f"tip {tip!r}, after reload {kept} px, expanded {back} px",
    )
    ctx.close()


def _page(b, url: str, token: str, **kw):
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, timezone_id="UTC", **kw)
    if token:
        ctx.add_init_script(f"sessionStorage.setItem({KEY!r}, {token!r})")
    pg = ctx.new_page()
    pg.goto(url)
    pg.wait_for_selector("#panel > *")
    return ctx, pg


def check_topbar(b, url: str, token: str, check) -> None:
    """The top bar (#90): each tab's title, the device chip with one device, Refresh."""
    ctx, pg = _page(b, url, token)
    titles = {}
    for tab in TABS:
        open_tab(pg, tab)
        label = pg.text_content(f"nav.side [data-tab={tab}] .label")
        titles[tab] = [label, pg.text_content("#tab-title")]
    check(
        "top bar: the open tab's title",
        all(a == b and a for a, b in titles.values()),
        json.dumps(titles),
    )
    chip = pg.evaluate(
        """() => { const s = document.querySelector('#device-select');
                   return {shown: s.getClientRects().length > 0, value: s.value,
                           options: s.options.length}; }"""
    )
    # Refresh fetches at once, not at the device's interval.
    try:
        with pg.expect_request(lambda r: r.url.endswith("/api/v1/devices"), timeout=500):
            pg.locator("#refresh").click()
        refreshed = True
    except Exception:  # noqa: BLE001
        refreshed = False
    check(
        "top bar: device chip shown, Refresh fetches now",
        chip["shown"] and chip["value"] and chip["options"] >= 1 and refreshed,
        json.dumps({**chip, "refresh fetched within 0.5 s": refreshed}),
    )
    ctx.close()


def check_theme(b, url: str, token: str, check) -> None:
    """The theme (#90): the system's until picked, the switch kept after a reload, Settings
    back to System; with the system light, the switch makes it dark."""
    bg = "() => getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()"
    ctx, pg = _page(b, url, token, color_scheme="dark")
    seen = {"system dark": pg.evaluate(bg), "offers": pg.get_attribute("#theme", "title")}
    pg.locator("#theme").click()
    seen["switched"] = pg.evaluate(bg)
    pg.reload()
    pg.wait_for_selector("#panel > *")
    seen["after reload"] = pg.evaluate(bg)
    open_settings(pg, "browser")
    pg.wait_for_selector("#theme-pick")
    pg.select_option("#theme-pick", "system")
    seen["back to system"] = pg.evaluate(bg)
    seen["kept"] = pg.evaluate("() => localStorage.getItem('modbus-bridge-theme')")
    ctx.close()
    ctx, pg = _page(b, url, token, color_scheme="light")
    seen["system light"] = pg.evaluate(bg)
    pg.locator("#theme").click()
    seen["switched to dark"] = pg.evaluate(bg)
    ctx.close()
    dark, light = "#0f172a", "#f1f5f9"
    check(
        "theme: system's until picked, switch kept, back to System",
        seen
        == {
            "system dark": dark,
            "offers": "Switch to light mode",
            "switched": light,
            "after reload": light,
            "back to system": dark,
            "kept": None,
            "system light": light,
            "switched to dark": dark,
        },
        json.dumps(seen),
    )


SETTINGS = {  # each sub-tab (#92) and what only it shows
    "writes": "#allow-writes",
    "client": "h3:text-is('Modbus client')",
    "mqtt": "h3:text-is('MQTT')",
    "writable": "h3:text-is('Points that may be written')",
    "browser": "#nav-layout",
}


def check_settings(b, url: str, token: str, check) -> None:
    """Settings' sub-tabs (#92): each shows its part only, the open one is kept after a
    reload, and #settings/<section> opens one and is then cleared."""
    ctx, pg = _page(b, url, token)
    open_tab(pg, "settings")
    pg.wait_for_selector("#allow-writes, #panel .subtabs")
    labels = pg.eval_on_selector_all("#panel .subtabs button", "bs => bs.map(b => b.textContent)")
    shows = {}
    for section, own in SETTINGS.items():
        open_settings(pg, section)
        pg.wait_for_selector(f"#panel {own}")
        shows[section] = [k for k, sel in SETTINGS.items() if pg.locator(f"#panel {sel}").count()]
    pg.reload()
    pg.wait_for_selector("#panel > *")
    open_tab(pg, "settings")
    kept = pg.get_attribute("#panel .subtabs [aria-selected=true]", "data-section")
    # A link opened fresh, then one followed in the open page (only the fragment changes).
    pg.close()
    pg = ctx.new_page()
    pg.goto(url + "#settings/mqtt")
    pg.wait_for_selector("#panel h3:text-is('MQTT')")
    linked = [pg.text_content("#tab-title"), pg.evaluate("location.hash")]
    pg.goto(url + "#logs")
    pg.wait_for_selector("#panel .subtabs [data-section=app]")
    logs = pg.text_content("#tab-title")
    pg.goto(url + "#nope/x")
    pg.reload()
    pg.wait_for_selector("#panel > *")
    unknown = pg.text_content("#tab-title")
    ctx.close()
    seen = {"labels": labels, "shows": shows, "kept": kept, "linked": linked, "logs": logs,
            "unknown": unknown}  # fmt: skip
    check(
        "Settings: sub-tabs, each its own part, kept, #settings/mqtt opens one",
        labels == ["Writes", "Modbus client", "MQTT", "Write list", "This browser"]
        and all(v == [k] for k, v in shows.items())
        and kept == "browser"
        and linked == ["Settings", ""]
        and logs == "Logs"
        and unknown == "Dashboard",
        json.dumps(seen),
    )


def check_confirm(b, url: str, token: str, check) -> None:
    """The confirm dialog (#96), safely: Restart opens it, Escape closes it, nothing is sent.
    OK is never pressed here; the gates run against a device (the emulator)."""
    ctx, pg = _page(b, url, token)
    sent: list[str] = []
    pg.on("request", lambda r: sent.append(r.url) if r.method in ("POST", "PUT") else None)
    open_settings(pg, "client")
    restart = pg.locator("#panel").get_by_role("button", name="Restart", exact=True)
    restart.wait_for()
    seen = {"enabled": restart.is_enabled()}
    if seen["enabled"]:
        restart.click()
        seen["opened"] = pg.locator("#confirm").is_visible()
        seen["title"] = pg.text_content("#confirm-title")
        pg.keyboard.press("Escape")
        seen["closed"] = not pg.locator("#confirm").is_visible()
    seen["sent"] = sent
    ctx.close()
    check(
        "confirm dialog: Restart asks, Escape cancels, nothing sent",
        seen
        == {
            "enabled": True,
            "opened": True,
            "title": "Restart the Modbus client",
            "closed": True,
            "sent": [],
        },  # fmt: skip
        json.dumps(seen),
    )


CARD_ORDER = ["flow", "ac", "soc", "solar", "battery", "dispatch", "lifetime", "live", "history"]
TOPBAR = ["dots", "sources", "fetched", "refresh", "theme"]


def check_customise(b, url: str, token: str, check) -> None:
    """Customise (#103): hide a card, move Power History up, hide Refresh and SunSpec; kept
    after a reload; Reset brings back today's page; every card hidden says how to undo it.
    Only this browser context's storage changes; nothing is sent to the bridge."""

    def cards(pg) -> list[str]:
        open_tab(pg, "dashboard")
        pg.wait_for_selector("#panel > *")
        return pg.eval_on_selector_all(
            "#panel .dash > [data-card]", "e => e.map(c => c.dataset.card)"
        )

    def shown(pg) -> list[str]:
        return pg.evaluate(
            "ids => ids.filter(i =>"
            " getComputedStyle(document.getElementById(i)).display !== 'none')",
            ["device-select", "conn", *TOPBAR],
        )

    def open_dialog(pg) -> None:
        open_settings(pg, "browser")
        pg.locator("#customise-open").click()

    ctx, pg = _page(b, url, token)
    sent: list[str] = []
    pg.on("request", lambda r: sent.append(r.url) if r.method in ("POST", "PUT") else None)
    before = cards(pg)
    hide = next(c for c in before if c != "history")
    open_dialog(pg)
    seen = {
        "listed": pg.eval_on_selector_all("#customise-cards li", "e => e.map(l => l.dataset.card)"),
        "items": pg.eval_on_selector_all(
            "#customise-topbar li[data-item]", "e => e.map(l => l.dataset.item)"
        ),
        "locked": pg.locator("#customise-topbar li.locked input:disabled:checked").count(),
        "all ticked": pg.locator("#customise input[type=checkbox]:not(:checked)").count() == 0,
        "ends disabled": [
            pg.locator("#customise-cards li").first.locator("button").first.is_disabled(),
            pg.locator("#customise-cards li").last.locator("button").last.is_disabled(),
        ],
    }
    pg.locator(f"#cust-card-{hide}").uncheck()
    pg.get_by_role("button", name="Move Power History up").click()
    pg.locator("#cust-top-refresh").uncheck()
    pg.locator("#cust-top-sources").uncheck()
    pg.keyboard.press("Escape")
    seen["closed by Escape"] = not pg.locator("#customise").is_visible()
    pg.reload()
    pg.wait_for_selector("#panel > *")
    moved = CARD_ORDER[:7] + ["history", "live"]
    seen["kept order"] = cards(pg) == [c for c in moved if c in before and c != hide]
    seen["kept top bar"] = shown(pg)
    open_dialog(pg)
    pg.locator("#customise-reset").click()
    pg.mouse.click(5, 5)  # outside the box
    seen["closed by a click outside"] = not pg.locator("#customise").is_visible()
    seen["reset cards"] = cards(pg) == before
    seen["reset top bar"] = shown(pg)
    seen["reset kept"] = pg.evaluate(
        "() => ['modbus-bridge-dash', 'modbus-bridge-topbar'].map(k => localStorage.getItem(k))"
    )
    pg.evaluate(
        "ids => localStorage.setItem('modbus-bridge-dash', JSON.stringify({hidden: ids}))",
        CARD_ORDER,
    )
    pg.reload()
    pg.wait_for_selector("#panel > *")
    cards(pg)
    seen["all hidden says so"] = "Customise" in pg.text_content("#panel")
    seen["sent"] = sent
    ctx.close()
    check(
        "customise: cards and top bar hidden and moved, kept, Reset",
        seen
        == {
            "listed": CARD_ORDER,
            "items": TOPBAR,
            "locked": 2,
            "all ticked": True,
            "ends disabled": [True, True],
            "closed by Escape": True,
            "kept order": True,
            "kept top bar": ["device-select", "conn", "dots", "fetched", "theme"],
            "closed by a click outside": True,
            "reset cards": True,
            "reset top bar": ["device-select", "conn", *TOPBAR],
            "reset kept": [None, None],
            "all hidden says so": True,
            "sent": [],
        },  # fmt: skip
        json.dumps(seen),
    )


NAV_HELP = "Auto shows the bottom bar on phones and the sidebar on wider screens."


def check_help(b, url: str, token: str, check) -> None:
    """The (?) tips (#98), on Settings → This browser (read only): hover on a desktop, a
    click keeps it, a click outside closes it, it stays open over a redraw; a tap on a
    phone, inside the screen, and Escape closes it."""

    def shown(pg) -> bool:
        return pg.locator("[data-help=nav-layout] .help-pop").is_visible()

    seen = {}
    ctx, pg = _page(b, url, token)
    open_settings(pg, "browser")
    tip = pg.locator("[data-help=nav-layout] .help-tip")
    seen["text in view before"] = pg.locator(f"#panel :text('{NAV_HELP}')").is_visible()
    tip.hover()
    seen["hover"] = shown(pg) and NAV_HELP in pg.text_content("[data-help=nav-layout] .help-pop")
    pg.mouse.move(5, 890)
    seen["away"] = shown(pg)
    tip.click()
    pg.mouse.move(5, 890)
    seen["clicked, away"] = shown(pg)
    # A refresh as the timer starts it: clicking Refresh would be a click outside.
    pg.evaluate(
        "() => { window._n = 0; new MutationObserver(() => window._n++)"
        ".observe(document.querySelector('#panel'), {childList: true}); }"
    )
    pg.evaluate("refresh()")
    pg.wait_for_function("window._n > 0")
    seen["after a redraw"] = shown(pg)
    pg.mouse.click(700, 890)
    seen["click outside"] = shown(pg)
    ctx.close()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                        timezone_id="UTC")  # fmt: skip
    if token:
        ctx.add_init_script(f"sessionStorage.setItem({KEY!r}, {token!r})")
    pg = ctx.new_page()
    pg.goto(url + "#settings/browser")
    pg.wait_for_selector("[data-help=nav-layout] .help-tip")
    tip = pg.locator("[data-help=nav-layout] .help-tip")
    tip.tap()
    box = pg.locator("[data-help=nav-layout] .help-pop").bounding_box()
    seen["tap"] = shown(pg)
    seen["inside the screen"] = bool(box) and box["x"] >= 0 and box["x"] + box["width"] <= 390
    tip.tap()
    seen["second tap"] = shown(pg)
    tip.tap()
    pg.keyboard.press("Escape")
    seen["Escape"] = shown(pg)
    ctx.close()
    want = {"text in view before": False, "hover": True, "away": False, "clicked, away": True,
            "after a redraw": True, "click outside": False, "tap": True, "inside the screen": True,
            "second tap": False, "Escape": False}  # fmt: skip
    check(
        "help tips: hover, click, tap, Escape, kept over a redraw", seen == want, json.dumps(seen)
    )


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
                check_sidebar(b, url, token, check)
                check_topbar(b, url, token, check)
                check_theme(b, url, token, check)
                check_settings(b, url, token, check)
                check_confirm(b, url, token, check)
                check_help(b, url, token, check)
                check_customise(b, url, token, check)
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
