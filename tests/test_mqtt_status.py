"""Tests for the MQTT status the web page shows. Values are made up."""

from fastapi.testclient import TestClient
from test_api import AUTH, client, service  # noqa: F401 (fixtures)

from modbus_bridge import mqtt


def test_status_off_without_mqtt(client: TestClient) -> None:  # noqa: F811
    assert client.get("/api/v1/mqtt").status_code == 401
    assert client.get("/api/v1/mqtt", headers=AUTH).json() == {"enabled": False, "devices": []}


def test_status_of_the_in_process_publisher(client: TestClient) -> None:  # noqa: F811
    client.app.state.mqtt = {
        "enabled": True,
        "broker": "192.0.2.20:1883, without login, no TLS",
        "prefix": "modbus_bridge",
        "discovery_prefix": "homeassistant",
    }
    status = mqtt.STATUS["unit1"] = mqtt.PublisherStatus("unit1", broker="b")
    try:
        status.state, status.messages = "connected", 12
        status.fail("broker lost", "timed out")
        body = client.get("/api/v1/mqtt", headers=AUTH).json()
        assert body["enabled"] is True and body["prefix"] == "modbus_bridge"
        [dev] = body["devices"]
        assert (dev["device"], dev["state"], dev["messages"]) == ("unit1", "broker lost", 12)
        assert dev["last_error"] == "timed out" and dev["connected_since"] is None
        assert "password" not in str(body).lower()
    finally:
        mqtt.STATUS.pop("unit1", None)


def test_page_has_the_mqtt_section(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    assert "function renderMqtt()" in page and 'get("/mqtt")' in page
