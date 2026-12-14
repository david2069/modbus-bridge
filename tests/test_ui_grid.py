"""The Grid pill and the Grid Status tile (#108): SunSpec 701 ConnSt first, DERMode only on a
device without ConnSt. The made-up device from tests/test_api.py has no model 701, so the
test adds the two points to the bridge's answer. Needs Playwright and Google Chrome.
"""

import json

import pytest
from test_api import TOKEN, client, service  # noqa: F401 (fixtures)
from test_ui_nav import ORIGIN, Routed, browser_pass

sync_api = pytest.importorskip("playwright.sync_api")


def point(key: str, value) -> dict:
    model, name = key.split(".")
    return {"key": key, "name": name, "label": name, "units": None, "writable": False,
            "type": "enum16", "value": value, "available": True, "quirks": []}  # fmt: skip


class Patched(Routed):
    """As Routed, with ``extra`` points added to every /points answer."""

    extra: dict = {}

    def answer(self, route) -> None:
        req = route.request
        r = self.client.request(
            req.method,
            req.url.removeprefix(ORIGIN),
            headers={k: v for k, v in req.headers.items() if k.lower() != "host"},
            content=req.post_data_buffer,
        )
        body = r.content
        if req.url.endswith("/points") and r.status_code == 200:
            data = r.json()
            data["points"].update(self.extra)
            body = json.dumps(data).encode()
        headers = {k: v for k, v in r.headers.items() if k.lower() != "content-length"}
        route.fulfill(status=r.status_code, headers=headers, body=body)


@pytest.fixture
def page(client):  # noqa: F811
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"no Google Chrome for Playwright: {e}")
        routed = Patched(b, client)

        def show(*points: dict):
            routed.extra = {p["key"]: p for p in points}
            ctx = routed.new_context(viewport={"width": 1440, "height": 900})
            ctx.add_init_script(f"sessionStorage.setItem({browser_pass.KEY!r}, {TOKEN!r})")
            pg = ctx.new_page()
            pg.goto(f"{ORIGIN}/ui")
            pg.wait_for_selector("#panel > *")
            pg.wait_for_function("() => document.querySelector('#devices .pills')")
            return pg

        yield show
        b.close()


def grid(pg) -> dict:
    """The Grid pill (text, colour, source) and the Grid Status tile's text, if shown."""
    return pg.evaluate(
        """() => {
          const k = [...document.querySelectorAll('#devices .pills > span')]
            .find(s => s.querySelector('.k')?.firstChild?.textContent === 'Grid');
          const pill = k && k.querySelector('.pill');
          const tile = [...document.querySelectorAll('#panel .tile, #panel .card .tiles > *')]
            .find(t => /Grid Status/i.test(t.textContent));
          return { pill: pill ? pill.textContent : null,
                   colour: pill ? [...pill.classList].filter(c => c !== 'pill').join(' ') : null,
                   source: pill ? pill.title : null,
                   tile: tile ? tile.textContent.replace(/Grid Status/i, '').trim() : null };
        }"""
    )


def test_connst_is_shown_when_dermode_is_hidden(page) -> None:
    """As on the aGate: ConnSt implemented, DERMode hidden by fwh-q-dermode."""
    seen = grid(page(point("701.ConnSt", "CONNECTED")))
    assert seen["pill"] == "Connected"
    assert seen["colour"] == "ok"
    assert "701.ConnSt" in seen["source"]
    assert seen["tile"] is not None and seen["tile"].startswith("Connected")


def test_connst_wins_over_dermode_and_disconnected_is_red(page) -> None:
    seen = grid(
        page(
            point("701.ConnSt", "DISCONNECTED"),
            point("701.DERMode", {"names": ["GRID_FOLLOWING"], "value": 1}),
        )
    )
    assert seen["pill"] == "Disconnected"
    assert seen["colour"] == "bad"
    assert "701.ConnSt" in seen["source"]
    assert seen["tile"].startswith("Disconnected")


def test_without_connst_dermode_still_shows(page) -> None:
    """Another device's DERMode is not lost: nothing removed (#108)."""
    seen = grid(page(point("701.DERMode", {"names": ["GRID_FORMING"], "value": 2})))
    assert seen["pill"] == "Grid Forming"
    assert seen["colour"] == "warn"
    assert "701.DERMode" in seen["source"]
