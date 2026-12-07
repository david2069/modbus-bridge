"""Tests for the bridge's own Home Assistant device (heartbeat and problem). Values are made up."""

import asyncio
import datetime as dt
import json
import re
from pathlib import Path

import httpx
from test_publisher_lifecycle import args
from test_removed import FakeMqtt

from modbus_bridge import bridge_device, mqtt
from modbus_bridge.mqtt_broker import Broker

LIVE = {"id": "a", "ready": True, "last_error": None, "refused": None, "paused": None}


def test_discovery_configs_as_the_siblings() -> None:
    problem, heartbeat = bridge_device.discovery("p")
    assert problem.topic == "homeassistant/binary_sensor/p_bridge/problem/config"
    assert heartbeat.topic == "homeassistant/sensor/p_bridge/heartbeat/config"
    p, h = json.loads(problem.payload), json.loads(heartbeat.payload)
    assert (p["unique_id"], p["device_class"], p["entity_category"]) == (
        "p_bridge_problem", "problem", "diagnostic")  # fmt: skip
    assert p["state_topic"] == p["json_attributes_topic"] == "p/bridge/problem"
    assert (h["unique_id"], h["device_class"], h["state_topic"]) == (
        "p_bridge_heartbeat", "timestamp", "p/bridge/heartbeat")  # fmt: skip
    # No availability: both stay readable while a device or the bridge is down.
    assert "availability" not in p and "availability" not in h
    assert p["device"]["identifiers"] == h["device"]["identifiers"] == ["p_bridge"]
    assert problem.retain and heartbeat.retain


def test_problem_follows_the_device_states() -> None:
    one = {"device": "a", "state": "live", "why": None}
    assert bridge_device.problem_payload([LIVE]) == {"problem": False, "open": 0, "devices": [one]}
    paused = {**LIVE, "id": "b", "paused": {"until": None}}
    failing = {**LIVE, "id": "c", "last_error": "timed out"}
    refused = {**LIVE, "id": "d", "refused": "another serial"}
    waiting = {**LIVE, "id": "e", "ready": False, "last_error": "no answer"}
    body = bridge_device.problem_payload([LIVE, paused, failing, refused, waiting])
    assert body["problem"] is True and body["open"] == 3
    assert [d["state"] for d in body["devices"]] == [
        "live", "paused", "failing", "refused", "not ready"]  # fmt: skip
    assert body["devices"][2]["why"] == "timed out"


def test_messages_carry_utc_time() -> None:
    now = dt.datetime(2026, 1, 2, 3, 4, 5, 678, tzinfo=dt.UTC)
    problem, beat = bridge_device.messages("p", [LIVE], now)
    assert (beat.topic, beat.payload) == ("p/bridge/heartbeat", "2026-01-02T03:04:05+00:00")
    assert json.loads(problem.payload)["problem"] is False


class Client(FakeMqtt):
    async def __aenter__(self) -> "Client":
        return self

    async def __aexit__(self, *exc) -> None:
        return None


def run_loop(tmp_path: Path, answer) -> Client:
    client = Client()

    async def drive() -> None:
        task = asyncio.create_task(mqtt.run_bridge_device(
            args(tmp_path), lambda **kw: client, httpx.MockTransport(answer),
            Broker(host="192.0.2.20", port=1883), every=0.05))  # fmt: skip
        await asyncio.sleep(0.3)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(drive())
    return client


def test_heartbeat_only_after_the_api_answers(tmp_path: Path) -> None:
    client = run_loop(tmp_path, lambda request: httpx.Response(200, json=[LIVE]))
    topics = [t for t, _ in client.sent]
    assert topics[:2] == ["homeassistant/binary_sensor/modbus_bridge_bridge/problem/config",
                          "homeassistant/sensor/modbus_bridge_bridge/heartbeat/config"]  # fmt: skip
    assert topics.count("modbus_bridge/bridge/heartbeat") >= 3
    assert "homeassistant/status" in client.subscribed


def test_no_heartbeat_when_the_api_hangs_or_fails(tmp_path: Path) -> None:
    client = run_loop(tmp_path, lambda request: httpx.Response(503))
    assert "modbus_bridge/bridge/heartbeat" not in [t for t, _ in client.sent]


# #18: a bad API answer skips one heartbeat; the loop carries on


def bad_then_good(bad: httpx.Response, count: int = 2):
    calls = []

    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return bad if len(calls) <= count else httpx.Response(200, json=[LIVE])

    return answer, calls


def run_and_watch(tmp_path: Path, answer) -> tuple[Client, bool]:
    client = Client()

    async def drive() -> bool:
        task = asyncio.create_task(mqtt.run_bridge_device(
            args(tmp_path), lambda **kw: client, httpx.MockTransport(answer),
            Broker(host="192.0.2.20", port=1883), every=0.05))  # fmt: skip
        await asyncio.sleep(0.4)
        alive = not task.done()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return alive

    return client, asyncio.run(drive())


def test_non_json_answer_skips_a_heartbeat_and_carries_on(tmp_path: Path, caplog) -> None:
    html = httpx.Response(200, text="<html>proxy error</html>")
    answer, calls = bad_then_good(html)
    client, alive = run_and_watch(tmp_path, answer)
    assert alive, "the heartbeat task ended"
    assert len(calls) > 3
    beats = [t for t, _ in client.sent].count("modbus_bridge/bridge/heartbeat")
    assert 1 <= beats <= len(calls) - 2  # none for the two bad answers
    assert sum("Bridge heartbeat not sent" in r.getMessage() for r in caplog.records) >= 1


def test_answer_that_is_not_a_list_skips_a_heartbeat_and_carries_on(tmp_path: Path) -> None:
    answer, calls = bad_then_good(httpx.Response(200, json={"detail": "not a list"}))
    client, alive = run_and_watch(tmp_path, answer)
    assert alive, "the heartbeat task ended"
    assert len(calls) > 3
    assert "modbus_bridge/bridge/heartbeat" in [t for t, _ in client.sent]


# #17: a unique MQTT client id per install (FranklinWH Modbus Bridge #118)


def connected_id(tmp_path: Path, **extra) -> str:
    seen: list[str] = []
    client = Client()

    def connect(**kw):
        seen.append(kw["identifier"])
        return client

    async def drive() -> None:
        options = args(tmp_path)
        for name, value in extra.items():
            setattr(options, name, value)
        task = asyncio.create_task(mqtt.run_bridge_device(
            options, connect, httpx.MockTransport(lambda r: httpx.Response(200, json=[LIVE])),
            Broker(host="192.0.2.20", port=1883), every=0.05))  # fmt: skip
        await asyncio.sleep(0.1)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(drive())
    return seen[0]


def test_bridge_device_client_id_is_unique_per_start(tmp_path: Path) -> None:
    first, second = connected_id(tmp_path), connected_id(tmp_path)
    for one in (first, second):
        assert re.fullmatch(r"modbus_bridge_bridge_[0-9a-f]{8}", one), one
    assert first != second


def test_client_id_is_saved_in_the_settings_folder(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    first = mqtt.bridge_client_id("modbus_bridge", folder)
    assert (folder / "mqtt-client-id").read_text().strip() == first
    assert mqtt.bridge_client_id("modbus_bridge", folder) == first


def test_a_client_id_someone_set_is_kept(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    (folder / "mqtt-client-id").write_text("my-broker-acl-id\n")
    assert mqtt.bridge_client_id("modbus_bridge", folder) == "my-broker-acl-id"


def test_run_with_settings_uses_the_saved_id(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    saved = mqtt.bridge_client_id("modbus_bridge", folder)
    assert connected_id(tmp_path, bridge_client_id=saved) == saved
