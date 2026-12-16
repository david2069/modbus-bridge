"""The Battery Dispatch card (#110): the FranklinWH set's N12 result, and while 17022 DispEna is
1 the last command's mode, power, target SoC and time limit. The made-up device from
tests/test_api.py has none of these points, so the test adds them to the bridge's answer
(as tests/test_ui_grid.py). Needs Playwright and Google Chrome.
"""

import pytest
from test_api import TOKEN, client, service  # noqa: F401 (fixtures)
from test_ui_grid import Patched
from test_ui_nav import ORIGIN, browser_pass

sync_api = pytest.importorskip("playwright.sync_api")


def point(key: str, value, units=None, available=True) -> dict:
    return {"key": key, "name": key.split(".", 1)[1], "label": key, "units": units,
            "writable": False, "type": "uint16", "value": value, "available": available,
            "quirks": []}  # fmt: skip


def at(ena, label, wset=0, status="on_grid", timeout=180, wmod=1, w=-2000, pct=0) -> list[dict]:
    """The card's points; 17023-17027 hold a charge command whatever 17022 reads, and M704 a
    2000 W charge (WSet < 0) whatever WSetEna reads."""
    names = ["DISABLED", "ENABLED"]
    return [
        point("label.battery_dispatch", label),
        point("raw.disp_ena", ena),
        point("raw.disp_mod", 1),
        point("raw.disp_w", 2000, "W"),
        point("raw.disp_soc", 99.0, "%"),
        point("raw.disp_timeout", timeout, "s"),
        point("704.WSetEna", {"value": wset, "name": names[wset]}),
        point("704.WSetMod", {"value": wmod, "name": ["W_MAX_PCT", "WATTS"][wmod]}),
        point("704.WSet", w, "W"),
        point("704.WSetPct", pct, "%"),
        point("label.agate_status", status),
    ]


@pytest.fixture
def page(client):  # noqa: F811
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"no Google Chrome for Playwright: {e}")
        routed = Patched(b, client)

        def show(points: list[dict]):
            routed.extra = {p["key"]: p for p in points}
            ctx = routed.new_context(viewport={"width": 1440, "height": 900})
            ctx.add_init_script(f"sessionStorage.setItem({browser_pass.KEY!r}, {TOKEN!r})")
            pg = ctx.new_page()
            pg.goto(f"{ORIGIN}/ui")
            pg.wait_for_selector("#panel .dash")
            return pg

        yield show
        b.close()


def card(pg) -> dict | None:
    """The card's rows as {label: (text, colour)}, or None when it is not drawn."""
    return pg.evaluate(
        """() => {
          const c = document.querySelector('#panel [data-card=dispatch]');
          if (!c) return null;
          return Object.fromEntries([...c.querySelectorAll('.row')].map(r => [
            r.querySelector('.l').firstChild.textContent,
            [r.querySelector('.val').textContent,
             [...r.querySelector('.val').classList].filter(k => k !== 'val').join(' ')]]));
        }"""
    )


def test_a_17000_dispatch_shows_its_command(page) -> None:
    pg = page(at(1, "force_extensions", status="dispatch_active"))
    assert card(pg) == {
        "Dispatch": ["Force (Modbus extensions)", "c-warn"],
        "Modbus extensions": ["Force Charge 2000 W, target 99%", ""],
        "Time limit (as set)": ["180s", ""],
        "aGate status": ["Dispatch Active", ""],
    }
    order = pg.eval_on_selector_all("#panel .dash > [data-card]", "e => e.map(c => c.dataset.card)")
    assert order.index("dispatch") == order.index("battery") + 1


def test_at_rest_the_last_command_is_not_shown(page) -> None:
    """17023-17027 and M704 keep the last command after a dispatch ends (#110): not shown as now."""
    assert card(page(at(0, "none"))) == {
        "Dispatch": ["None", "c-ok"],
        "aGate status": ["On Grid", ""],
    }


@pytest.mark.parametrize(
    ("ena", "label", "wset", "text"),
    [
        (0, "force_sunspec", 1, "Force (Modbus SunSpec)"),
        (1, "force_both", 1, "Force (Modbus SunSpec and Modbus extensions)"),
        (0, "source_unknown", 0, "Dispatch active (source unknown)"),
    ],
)
def test_each_source_is_named(page, ena, label, wset, text) -> None:
    seen = card(page(at(ena, label, wset=wset, status="dispatch_active")))
    assert seen["Dispatch"] == [text, "c-warn"]
    assert ("Modbus extensions" in seen) is (ena == 1)
    assert ("Modbus SunSpec" in seen) is (wset == 1)
    assert "VPP" not in str(seen)


@pytest.mark.parametrize(
    ("wmod", "w", "pct", "text"),
    [
        (1, -2000, 0, "Force Charge 2000 W"),
        (1, 1500, 0, "Force Discharge 1500 W"),
        (0, 0, 40, "Force Discharge 40% of maximum power"),
        (0, 0, -25.5, "Force Charge 25.5% of maximum power"),
    ],
)
def test_the_sunspec_command(page, wmod, w, pct, text) -> None:
    """M704's sign: > 0 discharging (franklinwh-modbus dispatch_source)."""
    seen = card(page(at(0, "force_sunspec", wset=1, wmod=wmod, w=w, pct=pct)))
    assert seen["Modbus SunSpec"] == [text, ""]


def test_unknown_is_grey(page) -> None:
    seen = card(page(at(0, "unknown")))
    assert seen["Dispatch"] == ["Not known (a register could not be read)", "c-muted"]


def test_no_time_limit(page) -> None:
    seen = card(page(at(1, "force_extensions", timeout=0xFFFFFFFF)))
    assert seen["Time limit (as set)"] == ["No limit", ""]


def test_a_part_of_the_command_with_no_value_is_a_dash(page) -> None:
    pts = at(1, "force_extensions")
    pts[3] = point("raw.disp_w", None, "W", available=False)
    assert card(page(pts))["Modbus extensions"] == ["Force Charge — W, target 99%", ""]


def test_no_value_is_a_dash_not_none(page) -> None:
    pts = at(1, None)
    pts[0]["available"] = False
    pts[1] = point("raw.disp_ena", None, available=False)
    seen = card(page(pts))
    assert seen["Dispatch"] == ["—", "c-muted none"]
    assert "Modbus extensions" not in seen  # 17022 has no value: not known to be dispatching


def test_not_drawn_without_the_franklinwh_rule(page) -> None:
    """A device with M704 but not the FranklinWH set gets no card."""
    pg = page([point("704.WSetEna", {"value": 1, "name": "ENABLED"})])
    assert card(pg) is None
