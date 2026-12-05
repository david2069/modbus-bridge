"""Tests for the Home Assistant entities view. Values are made up."""

import json

from fastapi.testclient import TestClient
from test_api import AUTH, client, service  # noqa: F401 (fixtures)

from modbus_bridge.mqtt_publisher import DiscoveryPublisher


def test_entities_match_the_discovery_configs(client: TestClient) -> None:  # noqa: F811
    assert client.get("/api/v1/devices/unit1/ha-entities").status_code == 401
    body = client.get("/api/v1/devices/unit1/ha-entities", headers=AUTH).json()
    assert body["publishing"] is False and body["prefix"] == "modbus_bridge"
    assert body["device"]["identifiers"] == ["modbus_bridge_sn_placeholder"]
    detail = client.get("/api/v1/devices/unit1", headers=AUTH).json()
    points = client.get("/api/v1/devices/unit1/points", headers=AUTH).json()["points"]
    publisher = DiscoveryPublisher(detail)
    assert len(body["entities"]) == len(points)
    for row in body["entities"]:
        message = publisher.discovery(points[row["key"]])
        config = json.loads(message.payload)
        assert row["config_topic"] == message.topic
        assert row["unique_id"] == config["unique_id"] and row["name"] == config["name"]
        assert row["enabled_by_default"] == config["enabled_by_default"]
        assert row["precision"] == config.get("suggested_display_precision")
    soc = next(r for r in body["entities"] if r["key"] == "713.SoC")
    assert (soc["device_class"], soc["unit"], soc["precision"], soc["state"]) == (
        "battery",
        "%",
        1,
        "87.5",
    )
    diag = [r for r in body["entities"] if r["key"].startswith("1.")]
    assert diag and all(r["category"] == "diagnostic" for r in diag)


def test_page_has_the_home_assistant_tab(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    assert 'data-tab="ha"' in page and "/ha-entities" in page


def test_page_has_the_quirks_side_list(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    assert "function drawQuirks()" in page and "function matchWords(" in page
    for label in ("Quirk sets", "Quirks", "Raw readings", "Rules", "Constants", "Write quirks"):
        assert f'"{label}"]' in page
