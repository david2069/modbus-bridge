"""Messages in the corner and the confirm dialog (#96), and a failed action that stays in
view (#95), in a real browser against a bridge in this process with Settings on.

Test plan: docs/test-plans/95-96-toasts-confirm.md. Needs Playwright and Google Chrome;
skipped without them. The mock device and all values are made up.
"""

import browser_pass  # tools/, on the path through test_ui_nav
import pytest
from test_api import AUTH, TOKEN
from test_pause_q7a import ONE, build
from test_ui_nav import ORIGIN, Routed

sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def page(tmp_path):
    """The page, the POST and PUT calls it sends, the bridge's services, client and units."""
    services, units, client, _folder = build(tmp_path)
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"no Google Chrome for Playwright: {e}")
        ctx = Routed(b, client).new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script(f"sessionStorage.setItem({browser_pass.KEY!r}, {TOKEN!r})")
        pg = ctx.new_page()
        sent: list[tuple[str, str]] = []
        errors: list[str] = []
        pg.on(
            "request",
            lambda r: (
                sent.append((r.method, r.url.split("/api/v1")[-1]))
                if r.method in ("POST", "PUT")
                else None
            ),
        )
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{ORIGIN}/ui")
        pg.wait_for_selector("#panel > *")
        yield pg, sent, services, client, units
        assert errors == []
        b.close()


@pytest.fixture
def ui(page):
    """The page, the POST and PUT calls it sends, the bridge's services and its client."""
    pg, sent, services, client, _units = page
    return pg, sent, services, client


@pytest.fixture
def ui_units(page):
    """As ``ui``, with the mock devices in place of the client."""
    pg, sent, services, _client, units = page
    return pg, sent, services, units


def dialog_open(pg) -> bool:
    return pg.locator("#confirm").is_visible()


def in_panel(pg, name: str):
    return pg.locator("#panel").get_by_role("button", name=name, exact=True)


def progress_open(pg) -> bool:
    return pg.locator("#progress").is_visible()


def progress_result(pg, timeout: float = 8000) -> str:
    """The dialog's result once it is done (#100)."""
    pg.wait_for_selector("#progress-result:not([hidden])", timeout=timeout)
    return pg.text_content("#progress-result")


def steps(pg) -> list[tuple[str, str]]:
    return [
        (li.get_attribute("class"), li.text_content()[1:])
        for li in pg.locator("#progress-steps li").all()
    ]


def test_restart_asks_first_and_reports_how_it_went(ui) -> None:
    pg, sent, _services, _client = ui
    browser_pass.open_settings(pg, "client")
    restart = in_panel(pg, "Restart")
    restart.click()
    assert dialog_open(pg)
    assert pg.text_content("#confirm-title") == "Restart the Modbus client"
    assert "unit1" in pg.text_content("#confirm-msg")
    pg.click("#confirm-cancel")
    assert not dialog_open(pg)
    restart.click()
    pg.keyboard.press("Escape")
    assert not dialog_open(pg)
    restart.click()
    pg.mouse.click(5, 5)  # outside the box
    assert not dialog_open(pg)
    assert sent == []
    restart.click()
    pg.click("#confirm-ok")
    assert progress_open(pg)
    assert pg.text_content("#progress-title") == "Restart the Modbus client"
    result = progress_result(pg)
    assert result.startswith("Modbus client restarted: the device answered, in ")
    assert pg.get_attribute("#progress-result", "class") == "ok"
    assert steps(pg) == [
        ("done", "Sent to the bridge"),
        ("done", "Waiting for the device to answer"),
    ]
    assert not pg.locator("#progress-retry").is_visible()
    assert not pg.locator(".toast").count()  # the dialog, not a toast
    pg.click("#progress-close")
    assert not progress_open(pg)
    assert sent == [("POST", "/devices/unit1/modbus-client/restart")]


def test_a_failed_action_stays_in_view_and_live_values_stay_live(ui) -> None:
    """#95, now in the dialog (#100): the refusal is shown with Try again, and the values
    are not marked stale."""
    pg, sent, _services, client = ui
    assert client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 10}).status_code == 200
    browser_pass.open_settings(pg, "client")
    pg.click("#refresh")
    in_panel(pg, "Restart").click()
    pg.click("#confirm-ok")
    result = progress_result(pg)
    assert result.startswith("The bridge refused it: 409") and "resume it first" in result
    assert pg.get_attribute("#progress-result", "class") == "fail"
    assert steps(pg) == [
        ("fail", "Sent to the bridge"),
        ("pending", "Waiting for the device to answer"),
    ]
    assert pg.locator("#progress-retry").is_visible()
    assert not pg.locator("#error").is_visible()
    assert "stale" not in (pg.get_attribute("#content", "class") or "")
    pg.keyboard.press("Escape")
    assert not progress_open(pg)
    assert sent == [("POST", "/devices/unit1/modbus-client/restart")]


def test_pause_asks_first_and_resume_does_not(ui) -> None:
    pg, sent, services, _client = ui
    browser_pass.open_settings(pg, "client")
    in_panel(pg, "Pause for 15 min").click()
    assert pg.text_content("#confirm-title") == "Pause the Modbus client"
    assert "unavailable in the API and in Home Assistant" in pg.text_content("#confirm-msg")
    pg.click("#confirm-ok")
    assert progress_result(pg).startswith("Modbus client paused for 15 min, in ")
    assert steps(pg)[1] == ("done", "Waiting for the connection to close")
    assert services["unit1"].pause is not None
    pg.click("#progress-close")
    in_panel(pg, "Resume now").click()
    assert not dialog_open(pg)
    assert pg.text_content("#progress-title") == "Resume the Modbus client"
    assert progress_result(pg).startswith("Modbus client resumed: the device answered, in ")
    assert sent == [
        ("POST", "/devices/unit1/modbus-client/pause"),
        ("POST", "/devices/unit1/modbus-client/resume"),
    ]


def another_device(units) -> None:
    """The mock now answers with another serial: the bridge refuses it after a restart."""
    units["unit1"].holding[40000][2 + 2 + 48] = 0x4F54


def test_a_device_that_does_not_come_back_is_not_a_success(ui_units) -> None:
    pg, sent, _services, units = ui_units
    browser_pass.open_settings(pg, "client")
    pg.evaluate("PROGRESS_LIMIT_S = 3")
    another_device(units)
    in_panel(pg, "Restart").click()
    pg.click("#confirm-ok")
    assert pg.locator("#progress-time").text_content().endswith("of 3 s")
    result = progress_result(pg)
    assert result.startswith("Not confirmed after 3 s. Now: unit1 refused")
    assert pg.get_attribute("#progress-result", "class") == "warn"
    assert steps(pg) == [
        ("done", "Sent to the bridge"),
        ("fail", "Waiting for the device to answer"),
    ]
    pg.click("#progress-retry")
    assert not dialog_open(pg)  # Try again does not ask again
    progress_result(pg)
    assert sent == [("POST", "/devices/unit1/modbus-client/restart")] * 2


def test_closed_early_the_result_comes_as_a_toast(ui_units) -> None:
    pg, _sent, _services, units = ui_units
    browser_pass.open_settings(pg, "client")
    pg.evaluate("PROGRESS_LIMIT_S = 3")
    another_device(units)
    in_panel(pg, "Restart").click()
    pg.click("#confirm-ok")
    pg.wait_for_selector("#progress-steps li.wait:has-text('Waiting for the device to answer')")
    pg.click("#progress-close")
    assert not progress_open(pg)
    toast = pg.locator(".toast.error")
    toast.wait_for(timeout=8000)
    assert toast.text_content().startswith("Restart the Modbus client: Not confirmed after 3 s.")
    pg.wait_for_timeout(4500)
    assert toast.is_visible()  # an error stays
    assert not progress_open(pg)


def test_pause_until_without_a_time_says_so_and_sends_nothing(ui) -> None:
    pg, sent, _services, _client = ui
    browser_pass.open_settings(pg, "client")
    in_panel(pg, "Pause until").click()
    pg.wait_for_selector(".toast.error:has-text('choose a time to pause until')")
    assert not dialog_open(pg)
    assert sent == []


def test_allow_writes_asks_first(ui) -> None:
    pg, sent, _services, _client = ui
    browser_pass.open_settings(pg, "writes")
    box = pg.locator("#allow-writes")
    before = box.is_checked()
    box.click()
    assert dialog_open(pg)
    assert pg.text_content("#confirm-title") == "Allow writes"
    pg.click("#confirm-cancel")
    assert pg.locator("#allow-writes").is_checked() == before
    assert sent == []
    pg.locator("#allow-writes").click()
    pg.click("#confirm-ok")
    word = "no longer allowed" if before else "allowed"
    pg.wait_for_selector(f".toast.success:has-text('Writes {word} for unit1')")
    assert pg.locator("#allow-writes").is_checked() != before
    assert sent == [("PUT", "/devices/unit1/settings/allow_writes")]


def test_the_gate_check_is_safe_and_passes(ui) -> None:
    """tools/browser_pass.py check_confirm, as the gates run it: nothing is sent."""
    pg, sent, services, client = ui
    checks: list = []
    browser = pg.context.browser
    routed = Routed(browser, client)
    browser_pass.check_confirm(
        routed, f"{ORIGIN}/ui", TOKEN, lambda n, ok, d="": checks.append((n, ok, d))
    )
    assert [ok for _, ok, _ in checks] == [True], checks
    assert services["unit1"].pause is None


def test_each_moved_explanation_is_in_its_tip(ui) -> None:
    """#98: the lines that were always shown are in the (?) tips, word for word."""
    pg, _sent, _services, _client = ui
    tips = {}
    for section in ("writes", "client", "browser"):
        browser_pass.open_settings(pg, section)
        pg.wait_for_selector("#panel .help")
        for w in pg.locator("#panel .help").all():
            tips[w.get_attribute("data-help")] = w.locator(".help-pop").text_content()
    assert tips["allow-writes"] == (
        "Saved here, this takes precedence over --allow-writes. Every change and every write "
        "is logged."
    )
    assert tips["nav-layout"] == (
        "Auto shows the bottom bar on phones and the sidebar on wider screens. "
        "Kept in this browser only."
    )
    assert tips["theme"] == (
        "System follows this device's light or dark setting. The switch in the top bar picks "
        "Dark or Light. Kept in this browser only."
    )
    assert "only one client" in tips["client"]
    assert "unavailable in the API and in Home Assistant" in tips["client"]
    # The status line stays in view.
    browser_pass.open_settings(pg, "writes")
    assert pg.locator("#panel p.small:has-text('Now ')").is_visible()
