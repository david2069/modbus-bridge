"""Tests for Q6a: writes through the API, with the "Allow writes" setting. Values are made up."""

import asyncio
import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from modbus_connection import ModbusExceptionError, ModbusTimeoutError
from modbus_connection.encode import encode_string
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from test_api import AUTH, TOKEN
from test_cli_q2 import token_file

from modbus_bridge import serve
from modbus_bridge.api import create_app
from modbus_bridge.quirks import QuirkSet
from modbus_bridge.service import DeviceService
from modbus_bridge.writes import (
    WriteRefused,
    WriteSetError,
    load_write_set,
    raw_for,
    resolve_access,
)

MODEL_704 = 40070  # after SunS (2) and Model 1 (2 + 66)
LIMIT = MODEL_704 + 15  # 704.WMaxLimPct
ENABLE = MODEL_704 + 14  # 704.WMaxLimPctEna
SCALE = MODEL_704 + 54  # 704.WMaxLimPct_SF
COMMAND = "/api/v1/devices/unit1/command"


def load(unit: MockModbusUnit, scale: int = 0, mirror: bool = False) -> None:
    common = [
        1, 66,
        *encode_string("ExampleMaker", length=16), *encode_string("ExampleModel", length=16),
        *encode_string("", length=8), *encode_string("1.0.0", length=8),
        *encode_string("SN-PLACEHOLDER", length=16), 1, 0,
    ]  # fmt: skip
    block = [704, 65] + [0] * 65
    block[15] = 50
    block[54] = scale & 0xFFFF
    unit.holding[40000] = [0x5375, 0x6E53, *common, *block, 0xFFFF, 0]
    if mirror:  # the chain also at base 0, as the aGate serves it on V12
        unit.holding[0] = [0x5375, 0x6E53, *common, *block, 0xFFFF, 0]


def register(unit: MockModbusUnit, address: int) -> int:
    return asyncio.run(unit.read_holding_registers(address, 1))[0]


WRITE_BASE0 = {
    "format": "modbus-bridge/quirk-set", "version": 1, "id": "test-w", "layer": "vendor",
    "match": {"manufacturer": "ExampleMaker"}, "source": "test",
    "writes": [{"id": "test-w-base0", "base": 0, "reason": "test"}],
}  # fmt: skip


def make(tmp_path: Path, *, allow: bool = False, settings: bool = True, scale: int = 0,
         mirror: bool = False, quirk_sets=(), quirks_off=()):  # fmt: skip
    connection = MockModbusConnection()
    unit = connection.for_unit(1)
    load(unit, scale, mirror)
    folder = tmp_path / "settings" if settings else None
    service = DeviceService(
        "unit1", unit, interval=60, reads=1, read_interval=0,
        write_set=load_write_set(), write_access=resolve_access("unit1", allow, folder),
        quirk_sets=[QuirkSet.from_json(q) for q in quirk_sets], quirks_off=quirks_off,
    )  # fmt: skip

    async def go():
        await connection.connect()
        await service.setup()
        service.ready = True  # as start() does, without the poll task

    asyncio.run(go())
    client = TestClient(create_app({"unit1": service}, [TOKEN]))
    return service, unit, client, folder


def log_lines(folder: Path) -> list[dict]:
    path = folder / "control-unit1.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


# (1) precedence and the start log


def test_saved_setting_takes_precedence(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    assert resolve_access("a", False, folder).source == "off (default)"
    assert resolve_access("a", True, folder).source == "on (--allow-writes)"
    service, _, client, _ = make(tmp_path)
    client.put("/api/v1/devices/unit1/settings/allow_writes", headers=AUTH, json={"value": False})
    access = resolve_access("unit1", True, folder)
    assert access.allowed is False
    assert access.source.startswith("off (settings file, set by token 1 at ")


def test_start_log_names_the_source(tmp_path: Path, monkeypatch, caplog) -> None:
    from test_devices_q5 import FakeConnection, build_args

    monkeypatch.setattr(serve, "ModbusConnection", FakeConnection)
    args = build_args(tmp_path, [{"id": "a", "host": "192.0.2.10"}])
    args.settings, args.allow_writes = tmp_path / "settings", True
    with caplog.at_level(logging.INFO, logger="modbus_bridge.serve"):
        serve.build(args)
    assert "Writes for a: on (--allow-writes)" in caplog.text


# (2) --allow-writes needs --settings


def test_allow_writes_without_settings_is_refused(tmp_path: Path, capsys) -> None:
    with pytest.raises(WriteSetError, match="needs --settings"):
        resolve_access("a", True, None)
    argv = ["--device-host", "192.0.2.10", "--token-file", str(token_file(tmp_path)),
            "--allow-writes"]  # fmt: skip
    assert serve.main(argv) == 2
    assert "--allow-writes needs --settings DIR" in capsys.readouterr().err


# (3) refusals: nothing is written, and each is logged


def test_writes_off_by_default(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 403 and "writes are off" in answer.json()["detail"]
    assert register(unit, LIMIT) == 50
    [entry] = log_lines(folder)
    assert (entry["action"], entry["who"], entry["status"]) == ("refused", "token 1", 403)


def test_no_settings_folder(tmp_path: Path) -> None:
    _, _, client, _ = make(tmp_path, settings=False)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 403 and "--settings" in answer.json()["detail"]
    answer = client.put("/api/v1/devices/unit1/settings/allow_writes", headers=AUTH,
                        json={"value": True})  # fmt: skip
    assert answer.status_code == 403
    assert client.get("/api/v1/devices/unit1/settings", headers=AUTH).json()["can_change"] is False


@pytest.mark.parametrize(
    "slug, value, status, message",
    [
        ("704.WMaxLimPct", 150, 422, "above the maximum 100"),
        ("704.WMaxLimPct", -1, 422, "below the minimum 0"),
        ("704.WMaxLimPct", 50.5, 422, "not a whole step of 1"),
        ("704.WMaxLimPct", "70", 422, "must be a number"),
        ("704.WMaxLimPct", True, 422, "must be a number"),
        ("704.WMaxLimPctEna", "MAYBE", 422, "DISABLED (0), ENABLED (1)"),
        ("704.WMaxLimPctEna", True, 422, "is not one of"),
        ("704.WSet", 10, 400, "not on the list"),
        (["704.WMaxLimPct"], 10, 400, "not on the list"),
    ],
)
def test_bad_values_are_refused(tmp_path: Path, slug, value, status, message) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": slug, "value": value})
    assert answer.status_code == status and message in answer.json()["detail"]
    assert (register(unit, LIMIT), register(unit, ENABLE)) == (50, 0)
    assert [e["action"] for e in log_lines(folder)] == ["refused"]


def test_not_ready_device(tmp_path: Path) -> None:
    service, _, client, _ = make(tmp_path, allow=True)
    service.ready = False
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 503


def test_body_must_be_slug_and_value(tmp_path: Path) -> None:
    _, _, client, _ = make(tmp_path, allow=True)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct"})
    assert answer.status_code == 422
    assert client.post(COMMAND, json={"slug": "704.WMaxLimPct", "value": 1}).status_code == 401


def test_scale_and_no_value_marker() -> None:
    nan = frozenset({0xFFFF})
    assert raw_for(50.4, -1, count=1, signed=False, nan=nan, key="k") == 504
    with pytest.raises(WriteRefused, match="no value"):
        raw_for(655.35, -2, count=1, signed=False, nan=nan, key="k")
    with pytest.raises(WriteRefused, match="does not fit"):
        raw_for(70000, 0, count=1, signed=False, nan=nan, key="k")


# (4) a write: right register, scaled, read back


def test_write_is_made_and_read_back(tmp_path: Path) -> None:
    service, unit, client, folder = make(tmp_path, allow=True, scale=-1)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70.5})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert (body["ok"], body["confirmed"], body["before"], body["after"]) == (True, True, 5.0, 70.5)
    assert register(unit, LIMIT) == 705
    enable = {"slug": "704.WMaxLimPctEna", "value": "ENABLED"}
    answer = client.post(COMMAND, headers=AUTH, json=enable)
    assert answer.json()["confirmed"] is True and register(unit, ENABLE) == 1
    actions = [(e["action"], e.get("asked"), e.get("after")) for e in log_lines(folder)]
    assert actions == [("write", 70.5, None), ("result", None, 70.5),
                       ("write", 1, None), ("result", None, 1)]  # fmt: skip


def test_mismatch_is_not_confirmed(tmp_path: Path) -> None:
    _, unit, client, _ = make(tmp_path, allow=True)
    unit.on_write(lambda event: unit.holding.update({LIMIT: 60}))
    body = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70}).json()
    assert (body["confirmed"], body["after"]) == (False, 60)
    assert "reads back 60" in body["detail"]


def test_write_waits_for_the_poll_lock(tmp_path: Path) -> None:
    service, unit, _, _ = make(tmp_path, allow=True)

    async def drive() -> tuple[int, int]:
        async with service._poll_lock:
            task = asyncio.create_task(service.command("704.WMaxLimPct", 70, "token 1"))
            await asyncio.sleep(0.05)
            during = (await unit.read_holding_registers(LIMIT, 1))[0]
        await task
        return during, (await unit.read_holding_registers(LIMIT, 1))[0]

    assert asyncio.run(drive()) == (50, 70)


# (5) a Modbus error


def test_modbus_error_gives_502(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    unit.fail_write(LIMIT, ModbusExceptionError(0x04, "server device failure"))
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    detail = answer.json()["detail"]
    assert answer.status_code == 502 and "gave an error for the write" in detail
    assert "it now reads 50 (it was 50)" in detail
    assert [e["action"] for e in log_lines(folder)] == ["write", "failed"]


# (6) the log


def test_no_write_without_a_log(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    (folder / "control-unit1.jsonl").mkdir(parents=True)  # cannot be appended to
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 500 and "not written" in answer.json()["detail"]
    assert register(unit, LIMIT) == 50


def test_switch_is_logged_and_saved(tmp_path: Path) -> None:
    service, _, client, folder = make(tmp_path)
    answer = client.put("/api/v1/devices/unit1/settings/allow_writes", headers=AUTH,
                        json={"value": True, "reason": "test"})  # fmt: skip
    assert answer.status_code == 200 and answer.json()["allow_writes"] is True
    assert service.write_access.allowed is True
    [entry] = log_lines(folder)
    assert (entry["action"], entry["before"], entry["after"], entry["reason"]) == (
        "allow_writes", False, True, "test")  # fmt: skip
    saved = json.loads((folder / "settings.json").read_text())
    assert saved["devices"]["unit1"]["allow_writes"]["value"] is True
    bad = client.put("/api/v1/devices/unit1/settings/allow_writes", headers=AUTH,
                     json={"value": "yes"})  # fmt: skip
    assert bad.status_code == 422


def test_broken_settings_file_stops_start(tmp_path: Path) -> None:
    folder = tmp_path / "settings"
    folder.mkdir()
    (folder / "settings.json").write_text("{")
    with pytest.raises(WriteSetError):
        resolve_access("a", False, folder)


# (7) a dry run


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    answer = client.post(f"{COMMAND}?dry=1", headers=AUTH,
                         json={"slug": "704.WMaxLimPct", "value": 30})  # fmt: skip
    assert answer.status_code == 200 and answer.json()["dry"] is True
    assert "nothing was sent" in answer.json()["detail"]
    assert register(unit, LIMIT) == 50 and log_lines(folder) == []


# (8) the settings answer and the page


def test_settings_answer_lists_the_writable_points(tmp_path: Path) -> None:
    _, _, client, _ = make(tmp_path)
    body = client.get("/api/v1/devices/unit1/settings", headers=AUTH).json()
    state = (body["allow_writes"], body["source"], body["can_change"])
    assert state == (False, "off (default)", True)
    limit = next(w for w in body["writable"] if w["key"] == "704.WMaxLimPct")
    assert (limit["min"], limit["max"], limit["value"], limit["on_device"]) == (0, 100, 50, True)
    enable = next(w for w in body["writable"] if w["key"] == "704.WMaxLimPctEna")
    assert enable["options"] == ["DISABLED", "ENABLED"]


def test_page_has_the_switch(tmp_path: Path) -> None:
    _, _, client, _ = make(tmp_path)
    page = client.get("/ui").text
    assert 'data-tab="settings"' in page and "Allow writes" in page
    assert "start the bridge with --settings DIR" in page


# The write quirk: write at another SunSpec base (FranklinWH, base 0)


def test_write_quirk_writes_at_base_0(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True, mirror=True, quirk_sets=[WRITE_BASE0])
    writes = []

    def mirror(event) -> None:  # the device applies it at both bases
        writes.append(event.address)
        unit.holding.update({event.address + 40000: event.values[0]})

    unit.on_write(mirror)
    body = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70}).json()
    assert writes == [LIMIT - 40000]
    assert body["confirmed"] is True and register(unit, LIMIT) == 70  # read back where polled
    assert "written at base 0: test-w-base0" in body["detail"]
    report = client.get("/api/v1/devices/unit1/quirks", headers=AUTH).json()
    assert [(w["id"], w["state"]) for w in report["writes"]] == [("test-w-base0", "active")]


def test_write_quirk_refused_without_base_0(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True, quirk_sets=[WRITE_BASE0])
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 409 and "does not answer SunSpec" in answer.json()["detail"]
    assert register(unit, LIMIT) == 50
    assert [e["action"] for e in log_lines(folder)] == ["refused"]


def test_write_quirk_switched_off(tmp_path: Path) -> None:
    _, unit, client, _ = make(tmp_path, allow=True, mirror=True, quirk_sets=[WRITE_BASE0],
                              quirks_off=["test-w-base0"])  # fmt: skip
    writes = []
    unit.on_write(lambda event: writes.append(event.address))
    body = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70}).json()
    assert writes == [LIMIT] and body["confirmed"] is True


# #12: a write whose read-back fails


def test_write_made_but_read_back_fails_is_reported_as_written(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    for name in ("write_register", "write_registers"):  # whichever the model write uses
        real = getattr(unit, name)

        async def write_then_go_silent(address: int, value, real=real) -> None:
            await real(address, value)
            unit.fail_requests(ModbusTimeoutError("no answer"))  # the read-back times out

        setattr(unit, name, write_then_go_silent)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    body = answer.json()
    assert answer.status_code == 200, body
    assert (body["ok"], body["confirmed"], body["after"]) == (True, False, None)
    assert "written 70" in body["detail"] and "could not be read back" in body["detail"]
    unit.fail_requests(None)
    assert register(unit, LIMIT) == 70
    entries = log_lines(folder)
    assert [e["action"] for e in entries] == ["write", "result"]
    assert entries[-1]["confirmed"] is False and entries[-1]["after"] is None


def test_read_before_write_fails_is_not_written(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    unit.fail_requests(ModbusTimeoutError("no answer"))
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 502 and "nothing was written" in answer.json()["detail"]
    unit.fail_requests(None)
    assert register(unit, LIMIT) == 50
    assert [e["action"] for e in log_lines(folder)] == ["refused"]
