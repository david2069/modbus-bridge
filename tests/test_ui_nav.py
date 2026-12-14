"""The sidebar or the bottom bar (#82), the sidebar's icon rail (#84), and the top bar and
theme (#90), Settings' sub-tabs (#92) and the (?) tips (#98), in a real browser against
the app in this process.

Uses tools/browser_pass.py's own checks, so the release gate and this test judge the page
the same way. Needs Playwright and Google Chrome; skipped without them (CI has neither, the
release gates G1 and G1s run the same checks).
"""

import pathlib
import sys

import pytest
from fastapi.testclient import TestClient
from test_api import TOKEN, client, service  # noqa: F401 (fixtures)

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "tools"))
import browser_pass  # noqa: E402

sync_api = pytest.importorskip("playwright.sync_api")
ORIGIN = "http://bridge.test"


class Routed:
    """A browser whose every new context is answered by ``client``, not the network."""

    def __init__(self, browser, client: TestClient) -> None:  # noqa: F811
        self.browser, self.client = browser, client

    def new_context(self, **kw):
        ctx = self.browser.new_context(**kw)
        ctx.route(f"{ORIGIN}/**", self.answer)
        return ctx

    def answer(self, route) -> None:
        req = route.request
        r = self.client.request(
            req.method,
            req.url.removeprefix(ORIGIN),
            headers={k: v for k, v in req.headers.items() if k.lower() != "host"},
            content=req.post_data_buffer,
        )
        route.fulfill(status=r.status_code, headers=dict(r.headers), body=r.content)


@pytest.fixture
def browser(client: TestClient):  # noqa: F811
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"no Google Chrome for Playwright: {e}")
        yield Routed(b, client)
        b.close()


def run_checks(browser, fn) -> list[dict]:
    checks: list[dict] = []
    fn(
        browser,
        lambda name, ok, detail="": checks.append({"check": name, "ok": bool(ok), "d": detail}),
    )
    return checks


def test_the_layout_follows_the_width_and_the_setting(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_layouts(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 10


def test_the_sidebar_collapses_and_its_footer_links(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_sidebar(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 2


def test_the_top_bar_names_the_tab_shows_the_device_and_refreshes(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_topbar(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 2


def test_the_theme_follows_the_system_until_picked(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_theme(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 1


def test_settings_has_sub_tabs_kept_and_linked(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_settings(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 1


def test_customise_cards_and_top_bar(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_customise(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 1


def test_help_tips_open_and_close(browser) -> None:
    checks = run_checks(
        browser, lambda b, check: browser_pass.check_help(b, f"{ORIGIN}/ui", TOKEN, check)
    )
    assert [c["check"] for c in checks if not c["ok"]] == [], checks
    assert len(checks) == 1


@pytest.mark.parametrize(("width", "via_more"), [(390, False), (360, True)])
def test_every_tab_opens_on_a_phone(browser, width: int, via_more: bool) -> None:
    ctx = browser.new_context(viewport={"width": width, "height": 800}, timezone_id="UTC")
    ctx.add_init_script(f"sessionStorage.setItem({browser_pass.KEY!r}, {TOKEN!r})")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"{ORIGIN}/ui")
    pg.wait_for_selector("#panel > *")
    in_sheet = pg.eval_on_selector_all("#more-tabs [data-tab]", "bs => bs.map(b => b.dataset.tab)")
    assert bool(in_sheet) == via_more
    for tab in browser_pass.TABS:
        browser_pass.open_tab(pg, tab)
        assert (
            pg.get_attribute(
                f"#bottom-nav [data-tab={tab}], #more-tabs [data-tab={tab}]", "aria-selected"
            )
            == "true"
        )
        assert not pg.locator("#more-sheet.open").count()
    assert errors == []
    ctx.close()
