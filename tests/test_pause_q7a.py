"""Tests for Q7a: pause, resume and restart the Modbus client. Values are made up."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from modbus_connection.mock import MockModbusConnection
from test_api import AUTH, TOKEN
from test_writes_q6a import LIMIT, load, register

from modbus_bridge import service as service_module
from modbus_bridge.api import create_app
from modbus_bridge.service import DeviceService, NotReadable
from modbus_bridge.writes import load_write_set, resolve_access

ONE = "/api/v1/devices/unit1/modbus-client"
ALL = "/api/v1/modbus-client"


class Clock:
    """Moves the bridge's clock in tests."""

    def __init__(self, monkeypatch) -> None:
        self.now = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
        monkeypatch.setattr(service_module, "utcnow", lambda: self.now)
        import modbus_bridge.api as api_module

        monkeypatch.setattr(api_module, "utcnow", lambda: self.now)

    def move(self, minutes: float) -> None:
        self.now += timedelta(minutes=minutes)


def build(tmp_path: Path, ids=("unit1",), *, settings: bool = True, share: bool = True,
          set_up: bool = True):  # fmt: skip
    """Devices on one mock connection (``share``), or each on its own."""
    folder = tmp_path / "settings" if settings else None
    services, units, connections = {}, {}, []
    shared = MockModbusConnection()
    for number, device_id in enumerate(ids, start=1):
        connection = shared if share else MockModbusConnection()
        if connection not in connections:
            connections.append(connection)
        unit = connection.for_unit(number)
        load(unit)
        units[device_id] = unit
        services[device_id] = DeviceService(
            device_id, unit, interval=60, reads=1, read_interval=0,
            write_set=load_write_set(), write_access=resolve_access(device_id, True, folder)
            if settings else resolve_access(device_id, False, None),
        )  # fmt: skip
    for service in services.values():
        service.peers = [s for d, s in services.items()
                         if units[d]._conn is units[service.device_id]._conn]  # fmt: skip
        service.load_pause()

    async def go():
        for connection in connections:
            await connection.connect()
        for service in services.values():
            if set_up and service.pause is None:
                await service.setup()
                service.ready = True
                await service.poll_once()

    asyncio.run(go())
    return services, units, TestClient(create_app(services, [TOKEN])), folder


def log(folder: Path, device_id: str = "unit1") -> list[dict]:
    path = folder / f"control-{device_id}.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def point(client: TestClient, device_id: str = "unit1") -> dict:
    points = client.get(f"/api/v1/devices/{device_id}/points", headers=AUTH).json()["points"]
    return points["704.WMaxLimPct"]


# (1) a pause closes the connection; nothing is read or written while paused
# (3) the points are unavailable with the reason; the summary shows it


def test_pause_closes_the_link_and_reads_nothing(tmp_path: Path, monkeypatch) -> None:
    Clock(monkeypatch)
    services, units, client, folder = build(tmp_path)
    unit = units["unit1"]
    answer = client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 30, "reason": "live test"})
    assert answer.status_code == 200, answer.text
    state = answer.json()
    assert (state["state"], state["until"], state["reason"], state["by"]) == (
        "paused", "2026-12-04T09:30:00+00:00", "live test", "token 1")  # fmt: skip
    assert not unit.connected
    seen = len(unit.read_events)
    asyncio.run(services["unit1"].poll_once())
    with pytest.raises(NotReadable, match="paused until"):
        asyncio.run(services["unit1"].read_registers("holding", 40000, 2))
    write = client.post("/api/v1/devices/unit1/command", headers=AUTH,
                        json={"slug": "704.WMaxLimPct", "value": 70})  # fmt: skip
    assert write.status_code == 503 and "paused until" in write.json()["detail"]
    assert len(unit.read_events) == seen and not unit.connected
    assert register(unit, LIMIT) == 50
    shown = point(client)
    assert shown["available"] is False and shown["value"] is None
    summary = client.get("/api/v1/devices/unit1", headers=AUTH).json()
    assert summary["paused"]["reason"] == "live test"
    assert "paused until 2026-12-04T09:30:00+00:00 (live test)" in summary["last_error"]
    assert client.get("/api/v1/health").status_code == 200


# (2) devices at the same address pause together; others do not


def test_a_pause_covers_the_connection(tmp_path: Path, monkeypatch) -> None:
    Clock(monkeypatch)
    ids = ("unit1", "unit2")
    services, units, client, _ = build(tmp_path, ids)
    state = client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 5}).json()
    assert state["devices"] == ["unit1", "unit2"]
    assert services["unit2"].pause is not None
    alone, alone_units, alone_client, _ = build(tmp_path / "b", ids, share=False)
    alone_client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 5})
    assert alone["unit2"].pause is None and alone_units["unit2"].connected
    assert point(alone_client, "unit2")["available"] is True


# (4) it resumes at the time, and is checked again


def test_resumes_at_its_time(tmp_path: Path, monkeypatch) -> None:
    clock = Clock(monkeypatch)
    services, units, client, folder = build(tmp_path)
    client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 1})
    clock.move(1)
    asyncio.run(services["unit1"].poll_once())
    assert services["unit1"].pause is None
    assert units["unit1"].connected
    assert point(client)["available"] is True
    assert [e["action"] for e in log(folder)] == ["pause", "resume"]
    assert log(folder)[-1]["why"] == "the pause ended at its time"
    assert "unit1" not in (json.loads((folder / "settings.json").read_text())["devices"].get(
        "unit1", {}).get("modbus_client", {}))  # fmt: skip


def test_resume_checks_the_device_again(tmp_path: Path, monkeypatch) -> None:
    Clock(monkeypatch)
    services, units, client, _ = build(tmp_path)
    client.post(f"{ONE}/pause", headers=AUTH, json={"until": None, "reason": "swap"})
    units["unit1"].holding[40000][2 + 2 + 48] = 0x4F54  # another serial while paused
    client.post(f"{ONE}/resume", headers=AUTH)
    assert services["unit1"].refused is not None and "another device" in services["unit1"].refused


# (5) resume on request


def test_resume_on_request(tmp_path: Path, monkeypatch) -> None:
    Clock(monkeypatch)
    services, _, client, folder = build(tmp_path)
    client.post(f"{ONE}/pause", headers=AUTH, json={"until": None})
    assert client.get(ONE, headers=AUTH).json()["until"] is None
    answer = client.post(f"{ONE}/resume", headers=AUTH, json={"reason": "test done"})
    assert answer.json()["state"] == "on"
    assert point(client)["available"] is True
    assert (log(folder)[-1]["action"], log(folder)[-1]["reason"]) == ("resume", "test done")


# (6) restart checks again; refused while paused


def test_restart(tmp_path: Path, monkeypatch) -> None:
    Clock(monkeypatch)
    services, units, client, folder = build(tmp_path)
    seen = len(units["unit1"].read_events)
    answer = client.post(f"{ONE}/restart", headers=AUTH)
    assert answer.status_code == 200 and answer.json()["state"] == "on"
    reads = [e.address for e in units["unit1"].read_events[seen:]]
    assert 40000 in reads  # SunSpec found again: checked before it is trusted
    assert log(folder)[-1]["action"] == "restart"
    client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 10})
    refused = client.post(f"{ONE}/restart", headers=AUTH)
    assert refused.status_code == 409 and "resume it first" in refused.json()["detail"]
    assert services["unit1"].pause is not None


# (7) saved: still paused after a bridge restart; one that ended while stopped is logged


def test_pause_survives_a_restart(tmp_path: Path, monkeypatch, caplog) -> None:
    clock = Clock(monkeypatch)
    _, _, client, _ = build(tmp_path)
    client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 30, "reason": "test"})
    with caplog.at_level(logging.WARNING, logger="modbus_bridge.service"):
        services, units, client, folder = build(tmp_path)
    assert services["unit1"].pause["reason"] == "test"
    assert services["unit1"].poller is None and not units["unit1"].read_events
    assert "is paused until 2026-12-04T09:30:00+00:00 (test), set by token 1" in caplog.text
    clock.move(31)
    services, _, _, folder = build(tmp_path)
    assert services["unit1"].pause is None
    assert log(folder)[-1]["why"] == "the pause ended while the bridge was stopped"


# (8) bad bodies are refused


@pytest.mark.parametrize("body", [
    {}, {"reason": "x"}, {"minutes": 5, "until": None}, {"minutes": 0}, {"minutes": 10081},
    {"minutes": True}, {"minutes": "5"}, {"until": "2026-12-04T08:00:00+00:00"},
    {"until": "2026-12-04T10:00:00"}, {"until": "soon"}, {"minutes": 5, "extra": 1},
    {"minutes": 5, "reason": 7}, [],
])  # fmt: skip
def test_bad_bodies(tmp_path: Path, monkeypatch, body) -> None:
    Clock(monkeypatch)
    services, _, client, folder = build(tmp_path)
    answer = client.post(f"{ONE}/pause", headers=AUTH, json=body)
    assert answer.status_code == 422
    assert services["unit1"].pause is None and not log(folder)


def test_needs_a_token(tmp_path: Path) -> None:
    _, _, client, _ = build(tmp_path)
    assert client.post(f"{ONE}/pause", json={"minutes": 5}).status_code == 401
    assert client.get(ONE).status_code == 401


# (9) without --settings, 403


def test_without_settings(tmp_path: Path) -> None:
    services, units, client, _ = build(tmp_path, settings=False)
    for path, body in (("pause", {"minutes": 5}), ("resume", None), ("restart", None)):
        answer = client.post(f"{ONE}/{path}", headers=AUTH, json=body)
        assert answer.status_code == 403 and "--settings" in answer.json()["detail"]
    assert services["unit1"].pause is None and units["unit1"].connected


# (10) a not-ready device is not tried while paused


def test_not_ready_device_waits_for_the_pause(tmp_path: Path, monkeypatch) -> None:
    from modbus_bridge import serve

    clock = Clock(monkeypatch)
    _, _, client, _ = build(tmp_path)
    client.post(f"{ONE}/pause", headers=AUTH, json={"minutes": 2})
    services, units, _, _ = build(tmp_path)  # restarted while paused: not set up
    service = services["unit1"]
    tries = []
    real = service.setup

    async def counted():
        tries.append(clock.now)
        await real()

    monkeypatch.setattr(service, "setup", counted)
    monkeypatch.setattr(serve, "SETUP_RETRY_SECONDS", 0.01)
    where = {"unit1": "192.0.2.10:502 unit 1"}

    async def go():
        task = asyncio.create_task(serve.retry_setup(service, services, where))
        await asyncio.sleep(0.05)
        assert not tries and service.setup_error.startswith("paused until")
        clock.move(2)
        await asyncio.wait_for(task, 1)
        await service.stop()

    asyncio.run(go())
    assert len(tries) == 1 and service.poller is not None and service.pause is None


# (11) every action is in the control log; (12) the bridge-wide paths act on every device


def test_whole_bridge(tmp_path: Path, monkeypatch) -> None:
    Clock(monkeypatch)
    services, units, client, _ = build(tmp_path, ("unit1", "unit2"), share=False)
    answer = client.post(f"{ALL}/pause", headers=AUTH, json={"until": None, "reason": "roll call"})
    assert [d["state"] for d in answer.json()["devices"]] == ["paused", "paused"]
    assert not any(unit.connected for unit in units.values())
    assert client.post(f"{ALL}/restart", headers=AUTH).status_code == 409
    states = client.get(ALL, headers=AUTH).json()["devices"]
    assert [(d["device"], d["state"]) for d in states] == [("unit1", "paused"), ("unit2", "paused")]
    client.post(f"{ALL}/resume", headers=AUTH)
    assert all(s.pause is None for s in services.values())
    assert client.post(f"{ALL}/restart", headers=AUTH).status_code == 200
    for device_id in ("unit1", "unit2"):
        actions = [e["action"] for e in log(tmp_path / "settings", device_id)]
        assert actions == ["pause", "resume", "restart"]
        assert all(e["who"] == "token 1" for e in log(tmp_path / "settings", device_id))
