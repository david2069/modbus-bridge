"""Tests for the read-only page at /ui (design P2U). Values are made up."""

import re

from fastapi.testclient import TestClient
from test_api import AUTH, client, service  # noqa: F401 (fixtures)

from modbus_bridge.api import model_name


def test_page_is_served_without_a_token(client: TestClient) -> None:  # noqa: F811
    res = client.get("/ui")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert "<title>Modbus Connection Bridge</title>" in res.text


def test_page_holds_no_device_data(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    for data in ("SN-PLACEHOLDER", "ExampleMaker", "ExampleModel", "87.5", "test-token-not-secret"):
        assert data not in page


def test_page_loads_nothing_from_outside(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    # Links a person clicks are not loads: the sidebar's GitHub, Docs and Issues (#84) open
    # in a new window. They are the only outside addresses allowed, and only in <a>.
    links = re.findall(
        r"""<a href="(https://[^"]+)" target="_blank" rel="noopener noreferrer\"""", page
    )
    assert links == [
        "https://github.com/david2069/modbus-bridge",
        "https://david2069.github.io/modbus-bridge/",
        "https://github.com/david2069/modbus-bridge/issues",
    ]
    for url in links:
        page = page.replace(f'<a href="{url}" target="_blank"', "<a")
    assert not re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", page)
    assert not re.search(r"""(fetch|import)\s*\(\s*["'`](https?:)?//""", page)
    assert "@import" not in page


def test_page_declares_its_icon_inline(client: TestClient) -> None:  # noqa: F811
    """Without it the browser asks for /favicon.ico and logs the 404 as an error (#68)."""
    page = client.get("/ui").text
    icons = re.findall(r"""<link rel="icon" href="([^"]*)">""", page)
    assert len(icons) == 1 and icons[0].startswith("data:image/svg+xml,")
    # The add-on icon's mark (#70, tools/make_addon_icons.py): green badge, white bolt.
    assert "%2310b981" in icons[0] and "M13 3L6 13h4l-1 8 7-10h-4z" in icons[0]


def test_device_answer_has_interval(client: TestClient) -> None:  # noqa: F811
    assert client.get("/api/v1/devices/unit1", headers=AUTH).json()["interval"] == 60
    assert client.get("/api/v1/devices", headers=AUTH).json()[0]["interval"] == 60


def test_data_still_needs_a_token(client: TestClient) -> None:  # noqa: F811
    for path in ("/devices", "/devices/unit1", "/devices/unit1/points", "/devices/unit1/quirks"):
        assert client.get("/api/v1" + path).status_code == 401


def test_chain_has_model_names(client: TestClient) -> None:  # noqa: F811
    chain = client.get("/api/v1/devices/unit1", headers=AUTH).json()["chain"]
    assert [(m["model_id"], m["name"]) for m in chain] == [
        (1, "Common"),
        (713, "DER Storage Capacity"),
    ]


def test_model_with_no_definition_has_no_name() -> None:
    assert model_name(1) == "Common"
    assert model_name(64999) is None


def test_chart_library_is_served_by_the_bridge(client: TestClient) -> None:  # noqa: F811
    """Chart.js 4.4.7 as FranklinWH Modbus Bridge ships it; the page's only script source."""
    res = client.get("/ui/chart.js")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/javascript")
    assert "Chart.js v4.4.7" in res.text
    assert "Released under the MIT License" in res.text
    page = client.get("/ui").text
    # relative to <base href> (#60)
    assert re.findall(r"""<script[^>]*\bsrc\s*=\s*["']([^"']+)""", page) == ["ui/chart.js"]


def test_ac_power_card_reads_the_inverter_models(client: TestClient) -> None:  # noqa: F811
    """A device without 701 (a plain inverter) fills AC Power from model 103, 102 or 101."""
    page = client.get("/ui").text
    assert 'return ["103", "102", "101"].map' in page
    for name in ("PhVphA", "A", "Hz", "PF", "VA", "VAr"):
        assert f'...inv("{name}")' in page


def test_power_history_reads_the_dashboard_points(client: TestClient) -> None:  # noqa: F811
    """The live chart's series, as FranklinWH Modbus Bridge's Power History card draws them."""
    page = client.get("/ui").text
    assert "Power History" in page
    assert "MAX_LIVE_POINTS = 180" in page
    for key in (
        "714.DCW",
        "701.W",
        "label.solar_total_power",
        "label.home_load_power",
        "713.SoC",
        "701.TmpAmb",
        "701.TmpCab",
        "label.battery_operating_mode",
    ):
        assert f'"{key}"' in page
