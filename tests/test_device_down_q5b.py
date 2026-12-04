"""Tests for Q5b: a device that cannot be read at start. All values are made up."""

import argparse
import asyncio
import logging
from pathlib import Path

import httpx
import pytest
from modbus_connection import ModbusConnectionError
from test_devices_q5 import build_args
from test_mqtt_publisher import DETAIL
from test_publisher_lifecycle import SNAPSHOT, Broker
from test_publisher_lifecycle import args as publisher_args

from modbus_bridge import mqtt, serve
from modbus_bridge.api import _summary
from modbus_bridge.quirks import QuirkError
from modbus_bridge.service import DeviceService
from modbus_bridge.sunspec import DeviceIdentity


class FakeConnection:
    down: set[tuple[str, int]] = set()

    def __init__(self, params, timeout) -> None:
        self.address = (params.host, params.port)

    async def connect(self) -> None:
        if self.address in FakeConnection.down:
            raise ModbusConnectionError(f"could not connect to {self.address[0]}")

    async def close(self) -> None:
        return None

    def for_unit(self, unit: int):
        return None


class FakePoller:
    def __init__(self) -> None:
        self.last_error = None
        self.removed: list[str] = []
        self.polls = 0
        self.failed: str | None = None
        self.snapshot: dict = {}
        self.implemented = argparse.Namespace(implemented=set(), source="test")

    async def poll(self) -> list:
        self.polls += 1
        return []

    def fail(self, reason: str) -> list:
        self.failed = reason
        return []


@pytest.fixture(autouse=True)
def all_up():
    FakeConnection.down = set()
    yield
    FakeConnection.down = set()


def bridge(tmp_path: Path, monkeypatch, outcomes: dict[str, list]):
    """Build the bridge for devices a (192.0.2.10) and b (192.0.2.11).

    ``outcomes`` gives, per device, what each set-up does in turn: a serial, or an
    error to raise. The last one repeats."""
    monkeypatch.setattr(serve, "ModbusConnection", FakeConnection)
    monkeypatch.setattr(serve, "SETUP_RETRY_SECONDS", 0.01)
    found: dict = {}

    def create_app(services, tokens, lifespan, security=None):
        found.update(services=services, lifespan=lifespan)

    monkeypatch.setattr(serve, "create_app", create_app)

    async def setup(self: DeviceService) -> None:
        steps = outcomes[self.device_id]
        outcome = steps.pop(0) if len(steps) > 1 else steps[0]
        if isinstance(outcome, BaseException):
            raise outcome
        identity = DeviceIdentity("ExampleMaker", "ExampleModel", None, "1.0", outcome, 1)
        self.device = argparse.Namespace(identity=identity)
        self.poller = FakePoller()

    monkeypatch.setattr(DeviceService, "setup", setup)
    serve.build(build_args(tmp_path, [{"id": "a", "host": "192.0.2.10"},
                                      {"id": "b", "host": "192.0.2.11"}]))  # fmt: skip
    return found["services"], found["lifespan"]


def run_for(lifespan, seconds: float, check=None):
    async def drive():
        async with lifespan(None):
            await asyncio.sleep(seconds)
            if check is not None:
                check()

    asyncio.run(drive())


# (1) the other device is served; the failing one is not ready, with the reason


def test_unreadable_device_does_not_stop_the_others(tmp_path, monkeypatch, caplog) -> None:
    down = ModbusConnectionError("could not connect to 192.0.2.11")
    services, lifespan = bridge(tmp_path, monkeypatch, {"a": ["SN-A"], "b": [down]})
    seen = {}

    def check():
        seen["a"], seen["b"] = _summary(services["a"]), _summary(services["b"])

    with caplog.at_level(logging.WARNING, logger="modbus_bridge.serve"):
        run_for(lifespan, 0.05, check)
    assert seen["a"]["ready"] is True
    assert seen["b"]["ready"] is False
    assert seen["b"]["last_error"].startswith(
        "ModbusConnectionError: could not connect to 192.0.2.11 (check"
    )
    assert "identity" not in seen["b"]
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    # (3) once at WARNING, though it is tried several times
    assert len(warnings) == 1 and "Device b (192.0.2.11:502 unit 1) cannot be read" in warnings[0]


def test_connection_down_at_start(tmp_path, monkeypatch) -> None:
    FakeConnection.down = {("192.0.2.11", 502)}
    services, lifespan = bridge(tmp_path, monkeypatch, {"a": ["SN-A"], "b": ["SN-B"]})
    seen = {}
    run_for(lifespan, 0.0, lambda: seen.update(b=_summary(services["b"])))
    assert seen["b"]["ready"] is False
    assert "could not connect to 192.0.2.11" in seen["b"]["last_error"]


# (2) it is served once it can be read


def test_device_is_served_once_readable(tmp_path, monkeypatch, caplog) -> None:
    down = ModbusConnectionError("could not connect")
    services, lifespan = bridge(tmp_path, monkeypatch, {"a": ["SN-A"], "b": [down, down, "SN-B"]})
    seen = {}
    with caplog.at_level(logging.INFO, logger="modbus_bridge.serve"):
        run_for(lifespan, 0.1, lambda: seen.update(b=_summary(services["b"])))
    assert seen["b"]["ready"] is True
    assert seen["b"]["identity"]["serial"] == "SN-B"
    assert "Device b (192.0.2.11:502 unit 1) set up after 3 tries" in caplog.text


# (4) a device that comes up later with a serial already taken is refused alone


def test_late_device_with_a_taken_serial_is_refused(tmp_path, monkeypatch, caplog) -> None:
    down = ModbusConnectionError("could not connect")
    services, lifespan = bridge(tmp_path, monkeypatch, {"a": ["SN-A"], "b": [down, "SN-A"]})
    seen = {}

    def check():
        seen["a"], seen["b"] = _summary(services["a"]), _summary(services["b"])

    with caplog.at_level(logging.ERROR, logger="modbus_bridge.serve"):
        run_for(lifespan, 0.1, check)
    assert seen["a"]["ready"] is True and seen["a"]["refused"] is None
    assert seen["b"]["ready"] is False
    assert "same serial SN-A as device a" in seen["b"]["refused"]
    assert services["b"].poller.failed == seen["b"]["refused"]  # first poll marked unavailable
    assert "Device b (192.0.2.11:502 unit 1) refused" in caplog.text


# (5) any other error at start still stops the bridge; later, it ends the retries


def test_other_error_at_start_stops(tmp_path, monkeypatch) -> None:
    services, lifespan = bridge(tmp_path, monkeypatch,
                                {"a": ["SN-A"], "b": [QuirkError("bad")]})  # fmt: skip
    with pytest.raises(QuirkError):
        run_for(lifespan, 0.0)


def test_other_error_later_ends_the_retries(tmp_path, monkeypatch) -> None:
    down = ModbusConnectionError("could not connect")
    steps = {"a": ["SN-A"], "b": [down, QuirkError("bad"), "SN-B"]}
    services, lifespan = bridge(tmp_path, monkeypatch, steps)
    seen = {}
    run_for(lifespan, 0.1, lambda: seen.update(b=_summary(services["b"])))
    assert seen["b"]["ready"] is False
    assert seen["b"]["last_error"].startswith("QuirkError: bad; not tried again")


# (7) stopping while a retry waits ends cleanly


def test_stop_while_retrying(tmp_path, monkeypatch) -> None:
    down = ModbusConnectionError("could not connect")
    services, lifespan = bridge(tmp_path, monkeypatch, {"a": ["SN-A"], "b": [down]})
    monkeypatch.setattr(serve, "SETUP_RETRY_SECONDS", 60.0)

    async def drive():
        async with asyncio.timeout(2):
            async with lifespan(None):
                await asyncio.sleep(0.01)

    asyncio.run(drive())


# (6) the publisher waits for a device that is not ready


def test_publisher_waits_until_ready(tmp_path, monkeypatch, caplog) -> None:
    monkeypatch.setattr(mqtt, "RETRY_SECONDS", 0.01)
    asked = {"n": 0}

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/events"):

            async def body():
                yield f"event: snapshot\nid: 1\ndata: {SNAPSHOT}\n\n".encode()
                await asyncio.sleep(60)

            return httpx.Response(200, content=body())
        asked["n"] += 1
        if asked["n"] <= 3:
            return httpx.Response(200, json={"id": "unit1", "ready": False,
                                             "last_error": "could not connect"})  # fmt: skip
        return httpx.Response(200, json=DETAIL)

    broker = Broker()

    async def drive() -> None:
        task = asyncio.create_task(
            mqtt.run(publisher_args(tmp_path), broker, httpx.MockTransport(answer))
        )
        await broker.online(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with caplog.at_level(logging.INFO, logger="modbus_bridge.mqtt"):
        asyncio.run(drive())
    assert asked["n"] >= 4
    waits = [r for r in caplog.records if "is not ready" in r.getMessage()]
    assert len(waits) == 1 and "could not connect" in waits[0].getMessage()
    assert "Device unit1 is ready" in caplog.text
