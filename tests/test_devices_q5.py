"""Tests for queue step Q5: several devices in one bridge. All values are made up."""

import argparse
import asyncio
import json
from pathlib import Path

import pytest
from test_cli_q2 import free_port, tiny_app, token_file

from modbus_bridge import mqtt, serve
from modbus_bridge.devices import DeviceConfig, DevicesError, from_args, load_devices
from modbus_bridge.service import DeviceService


def devices_file(tmp_path: Path, devices) -> Path:
    path = tmp_path / "devices.json"
    path.write_text(json.dumps({"devices": devices}))
    return path


def options(**given) -> argparse.Namespace:
    base = dict(devices=None, device_host=None, device_port=None, unit=None, device_id=None,
                pics=None)  # fmt: skip
    return argparse.Namespace(**{**base, **given})


# (1) the file


def test_file_with_defaults_and_relative_pics(tmp_path: Path) -> None:
    path = devices_file(tmp_path, [
        {"id": "agate", "host": "192.0.2.10", "port": 5020, "unit": 2, "pics": "p.json",
         "quirk_off": ["q-1"]},
        {"id": "inverter", "host": "192.0.2.11"},
    ])  # fmt: skip
    assert load_devices(path) == [
        DeviceConfig("agate", "192.0.2.10", 5020, 2, tmp_path / "p.json", ("q-1",)),
        DeviceConfig("inverter", "192.0.2.11", 502, 1, None, ()),
    ]


# (2) refusals


@pytest.mark.parametrize(
    "devices, message",
    [
        ([{"id": "a", "host": "192.0.2.10", "colour": "red"}], "unknown key"),
        ([{"id": "a b", "host": "192.0.2.10"}], "id must be"),
        ([{"id": "x" * 65, "host": "192.0.2.10"}], "id must be"),
        ([{"host": "192.0.2.10"}], "id must be"),
        ([{"id": "a"}], "host is required"),
        ([{"id": "a", "host": "192.0.2.10", "port": 0}], "port must be"),
        ([{"id": "a", "host": "192.0.2.10", "port": "502"}], "port must be"),
        ([{"id": "a", "host": "192.0.2.10", "unit": 256}], "unit must be"),
        ([{"id": "a", "host": "192.0.2.10", "unit": True}], "unit must be"),
        ([{"id": "a", "host": "192.0.2.10", "quirk_off": "q"}], "quirk_off"),
        ([{"id": "a", "host": "192.0.2.10"}, {"id": "a", "host": "192.0.2.11"}], "given twice"),
        ([{"id": "a", "host": "192.0.2.10"}, {"id": "b", "host": "192.0.2.10", "unit": 1}],
         "the same device"),
        ([], "at least one"),
        (["not an object"], "must be an object"),
    ],
)  # fmt: skip
def test_bad_file_is_refused(tmp_path: Path, devices, message) -> None:
    with pytest.raises(DevicesError, match=message):
        load_devices(devices_file(tmp_path, devices))


def test_bad_json_and_extra_top_key(tmp_path: Path) -> None:
    path = tmp_path / "devices.json"
    path.write_text("{")
    with pytest.raises(DevicesError, match="not valid JSON"):
        load_devices(path)
    path.write_text(json.dumps({"devices": [], "more": 1}))
    with pytest.raises(DevicesError, match='one key, "devices"'):
        load_devices(path)


@pytest.mark.parametrize("single", ["device_host", "device_port", "unit", "device_id", "pics"])
def test_devices_with_single_options_is_refused(tmp_path: Path, single) -> None:
    path = devices_file(tmp_path, [{"id": "a", "host": "192.0.2.10"}])
    with pytest.raises(DevicesError, match="--devices cannot be used with --"):
        from_args(options(devices=path, **{single: "x"}))


def test_no_device_at_all_is_refused() -> None:
    with pytest.raises(DevicesError, match="give --device-host"):
        from_args(options())


# (3) the single-device options


def test_single_device_as_before() -> None:
    assert from_args(options(device_host="192.0.2.10")) == [
        DeviceConfig("unit1", "192.0.2.10", 502, 1)
    ]
    assert from_args(options(device_host="192.0.2.10", unit=3, device_port=5020)) == [
        DeviceConfig("unit3", "192.0.2.10", 5020, 3)
    ]


# (4) one connection and lock per address


class FakeConnection:
    made: list["FakeConnection"] = []

    def __init__(self, params, timeout) -> None:
        self.address = (params.host, params.port)
        FakeConnection.made.append(self)

    def for_unit(self, unit: int):
        return ("unit", self.address, unit)


def build_args(tmp_path: Path, devices) -> argparse.Namespace:
    return argparse.Namespace(
        token_file=token_file(tmp_path), quirks=[], quirk_off=[], timeout=1.0, interval=5.0,
        user_quirks=None, settings=None, allow_writes=False,
        **vars(options(devices=devices_file(tmp_path, devices))),
    )  # fmt: skip


def test_same_address_shares_connection_and_lock(tmp_path: Path, monkeypatch) -> None:
    FakeConnection.made = []
    monkeypatch.setattr(serve, "ModbusConnection", FakeConnection)
    services: dict[str, DeviceService] = {}
    monkeypatch.setattr(
        serve, "create_app", lambda found, tokens, lifespan, security=None: services.update(found)
    )
    serve.build(build_args(tmp_path, [
        {"id": "a1", "host": "192.0.2.10", "unit": 1},
        {"id": "a2", "host": "192.0.2.10", "unit": 2},
        {"id": "b", "host": "192.0.2.11", "unit": 1},
    ]))  # fmt: skip
    assert [c.address for c in FakeConnection.made] == [("192.0.2.10", 502), ("192.0.2.11", 502)]
    assert services["a1"]._poll_lock is services["a2"]._poll_lock
    assert services["a1"]._poll_lock is not services["b"]._poll_lock
    assert services["a2"]._unit == ("unit", ("192.0.2.10", 502), 2)


def test_quirk_off_per_device_is_checked(tmp_path: Path, monkeypatch) -> None:
    from modbus_bridge.quirks import QuirkError

    monkeypatch.setattr(serve, "ModbusConnection", FakeConnection)
    with pytest.raises(QuirkError):
        serve.build(build_args(tmp_path, [{"id": "a", "host": "192.0.2.10",
                                           "quirk_off": ["no-such-quirk"]}]))  # fmt: skip


# (5) a shared lock keeps reads apart


class FakePoller:
    def __init__(self, seen: dict[str, int]) -> None:
        self.seen = seen
        self.last_error = None
        self.removed: list[str] = []

    async def poll(self) -> list:
        self.seen["now"] += 1
        self.seen["most"] = max(self.seen["most"], self.seen["now"])
        await asyncio.sleep(0.05)
        self.seen["now"] -= 1
        return []


@pytest.mark.parametrize("shared, most", [(True, 1), (False, 2)])
def test_shared_lock_keeps_polls_apart(shared: bool, most: int) -> None:
    async def drive() -> int:
        seen = {"now": 0, "most": 0}
        lock = asyncio.Lock()
        services = [DeviceService(f"u{n}", None, interval=5.0, poll_lock=lock if shared else None)
                    for n in (1, 2)]  # fmt: skip
        for service in services:
            service.poller = FakePoller(seen)
        await asyncio.gather(*(service.poll_once() for service in services))
        return seen["most"]

    assert asyncio.run(drive()) == most


# (6) and (7) one publisher per device


def run_records(monkeypatch, fail: str | None = None) -> list[str]:
    started: list[str] = []

    async def fake_run(args, connect=None, transport=None, broker=None) -> None:
        started.append(args.device_id)
        await asyncio.sleep(0.05)
        if args.device_id == fail:
            raise RuntimeError("another serial")
        if fail is not None:
            try:
                await asyncio.sleep(60)
            finally:
                started.append(f"{args.device_id} stopped")

    async def fake_bridge(*args, **kwargs) -> None:
        started.append("bridge device")
        await asyncio.sleep(60)

    monkeypatch.setattr(mqtt, "run", fake_run)
    monkeypatch.setattr(mqtt, "run_bridge_device", fake_bridge)
    return started


def test_one_failing_publisher_stops_all_with_1(tmp_path: Path, monkeypatch) -> None:
    started = run_records(monkeypatch, fail="b")
    monkeypatch.setattr(serve, "build", lambda args: tiny_app([]))
    path = devices_file(tmp_path, [{"id": "a", "host": "192.0.2.10"},
                                   {"id": "b", "host": "192.0.2.11"}])  # fmt: skip
    argv = ["--devices", str(path), "--token-file", str(token_file(tmp_path)),
            "--listen-port", str(free_port()), "--mqtt", "--mqtt-host", "192.0.2.20"]  # fmt: skip
    code = serve.main(argv)
    assert code == 1
    assert sorted(started) == ["a", "a stopped", "b", "bridge device"]


def test_separate_publisher_with_two_device_ids(tmp_path: Path, monkeypatch) -> None:
    started = run_records(monkeypatch)
    argv = ["--api-url", "http://127.0.0.1:1", "--token-file", str(token_file(tmp_path)),
            "--device-id", "a", "--device-id", "b", "--mqtt-host", "192.0.2.20"]  # fmt: skip
    code = mqtt.main(argv)
    assert code == 0
    assert sorted(started) == ["a", "b", "bridge device"]


def test_publisher_error_names_the_device(monkeypatch) -> None:
    run_records(monkeypatch, fail="b")
    ns = argparse.Namespace(device_id=["a", "b"])
    with pytest.raises(mqtt.PublisherError, match="device b: another serial"):
        asyncio.run(mqtt.run_devices(ns, broker=object()))


# Found during the live run: two devices with one serial, and the start-up exit code


class Identified:
    def __init__(self, serial: str | None) -> None:
        self.device = argparse.Namespace(identity=argparse.Namespace(serial=serial))


def test_two_devices_with_one_serial_are_refused() -> None:
    where = {"a": "192.0.2.10:502 unit 1", "b": "192.0.2.11:502 unit 1", "c": "x", "d": "y"}
    services = {"a": Identified("SN1"), "b": Identified("SN1")}
    with pytest.raises(DevicesError, match="Devices a .* and b .* the same serial SN1"):
        serve.check_serials(services, where)
    # Different serials, or none, are fine.
    serve.check_serials({"a": Identified("SN1"), "b": Identified("SN2"),
                         "c": Identified(None), "d": Identified(None)}, where)  # fmt: skip


def test_failed_start_up_exits_with_3(tmp_path: Path, monkeypatch) -> None:
    from contextlib import asynccontextmanager

    from fastapi import FastAPI

    @asynccontextmanager
    async def lifespan(_app):
        raise DevicesError("same serial")
        yield

    monkeypatch.setattr(serve, "build", lambda args: FastAPI(lifespan=lifespan))
    argv = ["--device-host", "192.0.2.10", "--token-file", str(token_file(tmp_path)),
            "--listen-port", str(free_port())]  # fmt: skip
    with pytest.raises(SystemExit) as stopped:  # uvicorn exits with 3 itself
        serve.main(argv)
    assert stopped.value.code == 3
