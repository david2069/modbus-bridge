"""Tests for #51 part C: Home Assistant's Last Command and Last Command Result.

Test plan: docs/test-plans/51c-last-command.md. All values are made up."""

import asyncio
import json
from pathlib import Path

from test_api import AUTH
from test_device_event import follow_events
from test_mqtt_publisher import DETAIL, point
from test_writes_q6a import COMMAND, make

from modbus_bridge import commands
from modbus_bridge.api import event_stream, snapshot_json
from modbus_bridge.mqtt_publisher import DiscoveryPublisher
from modbus_bridge.service import CommandChanged, DeviceService
from modbus_bridge.writes import load_write_set, resolve_access

W = {"slug": "704.WMaxLimPct", "source": "api"}

# T1: the payload from the control log's rows


def test_fold_write_then_result() -> None:
    sent = commands.fold(None, {**W, "action": "write", "time": "t1", "asked": 70})
    assert (sent["command"], sent["message"], sent["result"]) == (
        "704.WMaxLimPct → 70", "Sent: 704.WMaxLimPct → 70…", "sent")  # fmt: skip
    done = commands.fold(sent, {**W, "action": "result", "time": "t2", "confirmed": True,
                                "detail": "written 70 and read back"})  # fmt: skip
    assert (done["message"], done["result"], done["time"], done["result_time"]) == (
        "Confirmed: 704.WMaxLimPct → 70", "confirmed", "t1", "t2")  # fmt: skip
    assert done["detail"] == "written 70 and read back" and done["source"] == "api"
    maybe = commands.fold(sent, {**W, "action": "result", "time": "t2", "confirmed": False})
    assert (maybe["result"], maybe["message"]) == ("accepted", "Accepted: 704.WMaxLimPct → 70")


def test_fold_failed_refused_and_other_rows() -> None:
    sent = commands.fold(None, {**W, "action": "write", "time": "t1", "asked": 70})
    failed = commands.fold(sent, {**W, "action": "failed", "time": "t2", "asked": 70,
                                  "error": "the device gave an error"})  # fmt: skip
    assert (failed["result"], failed["detail"], failed["time"]) == (
        "failed", "the device gave an error", "t1")  # fmt: skip
    refused = commands.fold(failed, {**W, "action": "refused", "time": "t3", "asked": 99,
                                     "error": "writes are off"})  # fmt: skip
    assert (refused["command"], refused["result"], refused["time"]) == (
        "704.WMaxLimPct → 99", "refused", "t3")  # fmt: skip
    assert commands.fold(refused, {"action": "pause", "time": "t4"}) == refused
    assert commands.fold(None, {"action": "allow_writes", "time": "t4"}) is None
    long = commands.fold(None, {**W, "action": "refused", "asked": "x" * 100, "time": "t"})
    assert len(long["command"]) <= 64 and len(long["message"]) <= 64
    assert set(commands.RESULTS) == {"sent", "accepted", "confirmed", "refused", "failed"}


# T2: through the API, the snapshot, a subscriber and the event stream


def test_write_updates_last_command_and_events(tmp_path: Path) -> None:
    service, _, client, _ = make(tmp_path, allow=True)
    queue = service.subscribe()
    client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    got = []
    while not queue.empty():
        item = queue.get_nowait()
        if isinstance(item, CommandChanged):
            got.append(item.payload["result"])
    assert got == ["sent", "confirmed"]
    snap = snapshot_json(service)
    assert snap["commands"] is True
    assert snap["last_command"]["message"] == "Confirmed: 704.WMaxLimPct → 70"

    async def stream() -> str:
        events = event_stream(service, keepalive=5)
        await anext(events)  # snapshot
        service._note_command({**W, "action": "refused", "time": "t", "asked": 1})
        second = await anext(events)
        await events.aclose()
        return second

    second = asyncio.run(stream())
    assert second.startswith("event: command\n")
    assert json.loads(second.split("data: ", 1)[1])["result"] == "refused"


# T3: a restart shows the last command again


def test_restart_seeds_from_the_control_log(tmp_path: Path) -> None:
    service, unit, client, folder = make(tmp_path, allow=True)
    client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    again = DeviceService("unit1", unit, interval=60, reads=1, read_interval=0,
                          write_set=load_write_set(),
                          write_access=resolve_access("unit1", True, folder))  # fmt: skip
    assert again.last_command()["message"] == "Confirmed: 704.WMaxLimPct → 70"
    off, _, _, _ = make(tmp_path / "off", settings=False)
    assert snapshot_json(off)["commands"] is False and off.last_command() is None


# T4: the configs and the state


def test_configs_and_state() -> None:
    publisher = DiscoveryPublisher(DETAIL)
    configs = {m.topic: json.loads(m.payload) for m in publisher.command_configs()}
    base = "homeassistant/sensor/modbus_bridge_sn_placeholder_0001"
    last, result = configs[f"{base}_last_command/config"], configs[
        f"{base}_last_command_result/config"]  # fmt: skip
    assert (last["name"], last["value_template"], last["icon"]) == (
        "Last Command", "{{ value_json.command }}", "mdi:console-line")  # fmt: skip
    assert (result["name"], result["value_template"], result["icon"]) == (
        "Last Command Result",
        "{{ value_json.message }}",
        "mdi:clipboard-check-outline",
    )
    assert "value_json.result" in result["json_attributes_template"]
    for config in (last, result):
        assert config["state_topic"] == config["json_attributes_topic"] == (
            "modbus_bridge/sn_placeholder_0001/last_command")  # fmt: skip
        assert config["device"]["identifiers"] == ["modbus_bridge_sn_placeholder_0001"]
        assert "availability" not in config
    [state] = publisher.command_state({"command": "a", "result": "sent"})
    assert state.retain and json.loads(state.payload) == {"command": "a", "result": "sent"}


# T5: the stale clean-up keeps them only while they are sent


def test_stale_keeps_command_configs_only_with_commands() -> None:
    publisher = DiscoveryPublisher(DETAIL)
    retained = {m.topic: m.payload for m in publisher.command_configs()}
    assert publisher.stale(retained, {}, commands=True) == []
    removed = publisher.stale(retained, {}, commands=False)
    assert sorted(uid for uid, _ in removed) == [
        "modbus_bridge_sn_placeholder_0001_last_command",
        "modbus_bridge_sn_placeholder_0001_last_command_result",
    ]


# T6: the publisher's event loop


def test_follow_publishes_configs_state_and_updates() -> None:
    publisher = DiscoveryPublisher(DETAIL)
    a = point("label.a", 1)
    payload = {"command": "704.WMaxLimPct → 70", "message": "Confirmed", "result": "confirmed"}
    newer = {**payload, "message": "Refused", "result": "refused"}
    client = follow_events(publisher, [
        ("snapshot", {"points": {"label.a": a}, "commands": True, "last_command": payload}),
        ("command", newer),
    ])  # fmt: skip
    topic = publisher.command_topic
    states = [json.loads(p)["result"] for t, p in client.sent if t == topic]
    assert states == ["confirmed", "refused"]
    assert {m.topic for m in publisher.command_configs()} <= set(client.retained)
    none = follow_events(DiscoveryPublisher(DETAIL), [
        ("snapshot", {"points": {"label.a": a}, "commands": False, "last_command": None}),
        ("command", newer),
    ])  # fmt: skip
    assert not any("last_command" in t for t, _ in none.sent)


# T7: the web page's Home Assistant view


def test_ha_view_lists_them_with_a_control_log(tmp_path: Path) -> None:
    _, _, client, _ = make(tmp_path, allow=True)
    client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    rows = client.get("/api/v1/devices/unit1/ha-entities", headers=AUTH).json()["entities"]
    mine = {r["key"]: r["state"] for r in rows if r["key"].startswith("last_command")}
    assert mine == {"last_command": "704.WMaxLimPct → 70",
                    "last_command_result": "Confirmed: 704.WMaxLimPct → 70"}  # fmt: skip
    _, _, plain, _ = make(tmp_path / "plain", settings=False)
    rows = plain.get("/api/v1/devices/unit1/ha-entities", headers=AUTH).json()["entities"]
    assert not any(r["key"].startswith("last_command") for r in rows)
