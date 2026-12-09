"""Tests for #51 part A: the control log in SQLite, with what was sent and the reply.

Test plan: docs/test-plans/51a-write-audit-store.md. All values are made up."""

import json
from pathlib import Path

from modbus_connection import ModbusExceptionError
from test_api import AUTH
from test_writes_q6a import COMMAND, LIMIT, WRITE_BASE0, log_lines, make, register

from modbus_bridge import control_log
from modbus_bridge.control_log import ControlLog

# T1: a write as sent and as answered


def test_write_row_has_address_raw_values_and_reply(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True, scale=-1)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 200, answer.text
    write, result = log_lines(folder)
    assert write["action"] == "write"
    assert (write["address"], write["values"]) == (LIMIT, [700])  # raw, at scale -1
    assert (write["before"], write["asked"], write["source"]) == (5.0, 70, "api")
    assert "reply" not in write  # nothing answered yet when it is logged
    assert (result["action"], result["reply"], result["after"]) == ("result", "ok", 70)
    assert "exception_code" not in result and register(unit, LIMIT) == 700
    assert write["time"].endswith("+00:00") and "." in write["time"]  # UTC, milliseconds


# T2: the address actually sent, after a write quirk


def test_write_row_has_the_moved_address(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True, mirror=True, quirk_sets=[WRITE_BASE0])
    unit.on_write(lambda e: unit.holding.update({e.address + 40000: e.values[0]}))
    client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    write, result = log_lines(folder)
    assert (write["address"], write["values"]) == (LIMIT - 40000, [70])
    assert result["reply"] == "ok"


# T3: the device's exception and its code


def test_failed_row_has_the_reply_and_exception_code(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    unit.fail_write(LIMIT, ModbusExceptionError(0x03, "illegal data value"))
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 502
    write, failed = log_lines(folder)
    assert (write["action"], write["address"], write["values"]) == ("write", LIMIT, [70])
    assert failed["action"] == "failed" and failed["exception_code"] == 3
    assert "illegal data value" in failed["reply"]


# T4: no database, no write (also tests/test_writes_q6a.py test_no_write_without_a_log)


def test_nothing_sent_when_the_row_cannot_be_saved(tmp_path: Path) -> None:
    _, unit, client, folder = make(tmp_path, allow=True)
    sent = []
    unit.on_write(lambda e: sent.append(e.address))
    (folder / "modbus-bridge.db").mkdir(parents=True)
    answer = client.post(COMMAND, headers=AUTH, json={"slug": "704.WMaxLimPct", "value": 70})
    assert answer.status_code == 500 and "not written" in answer.json()["detail"]
    assert sent == [] and register(unit, LIMIT) == 50


# T6: source on every row; a malformed slug is still logged


def test_source_on_every_row_and_odd_slug_logged(tmp_path: Path) -> None:
    _, _, client, folder = make(tmp_path)
    client.put("/api/v1/devices/unit1/settings/allow_writes", headers=AUTH, json={"value": True})
    client.post(COMMAND, headers=AUTH, json={"slug": ["704.WMaxLimPct"], "value": 70})
    rows = log_lines(folder)
    assert [r["action"] for r in rows] == ["allow_writes", "refused"]
    assert {r["source"] for r in rows} == {"api"}
    assert rows[1]["slug"] == '["704.WMaxLimPct"]'


# T7: retention, by age and by count


def test_retention_by_age_and_count(tmp_path: Path, monkeypatch) -> None:
    now = [1_000_000_000.0]
    log = ControlLog(tmp_path, "unit1", clock=lambda: now[0])
    log.add("t", "old")
    now[0] += 91 * 86400
    log.add("t", "new")
    assert [e["action"] for e in log.entries()] == ["new"]
    monkeypatch.setattr(control_log, "MAX_ROWS", 3)
    for n in range(5):
        log.add("t", f"n{n}")
    assert [e["action"] for e in log.entries()] == ["n2", "n3", "n4"]


def test_retention_spares_rows_within_90_days(tmp_path: Path) -> None:
    now = [1_000_000_000.0]
    log = ControlLog(tmp_path, "unit1", clock=lambda: now[0])
    log.add("t", "kept")
    now[0] += 89 * 86400
    log.add("t", "new")
    assert [e["action"] for e in log.entries()] == ["kept", "new"]


# T8: the file log from before #51 is imported once and left as it is


def test_old_file_log_imported_once(tmp_path: Path) -> None:
    old = tmp_path / "control-unit1.jsonl"
    lines = [
        {"time": "2026-12-05T01:00:00+00:00", "who": "token 1", "action": "write",
         "slug": "704.WMaxLimPct", "before": 50, "asked": 70},
        {"time": "2026-12-05T01:00:01+00:00", "who": "token 1", "action": "result",
         "slug": "704.WMaxLimPct", "after": 70, "confirmed": True},
    ]  # fmt: skip
    text = "".join(json.dumps(line) + "\n" for line in lines)
    old.write_text(text)
    log = ControlLog(tmp_path, "unit1")
    log.add("token 1", "pause")
    again = ControlLog(tmp_path, "unit1")  # a restart
    again.add("token 1", "resume")
    entries = again.entries()
    assert [e["action"] for e in entries] == ["write", "result", "pause", "resume"]
    assert entries[0]["time"] == "2026-12-05T01:00:00.000+00:00"
    assert (entries[0]["slug"], entries[0]["asked"], entries[1]["confirmed"]) == (
        "704.WMaxLimPct", 70, True)  # fmt: skip
    assert old.read_text() == text
    assert ControlLog(tmp_path, "unit2").entries() == []  # another device's rows apart


def test_entries_between_times(tmp_path: Path) -> None:
    now = [1_000.0]
    log = ControlLog(tmp_path, "unit1", clock=lambda: now[0])
    for action in ("a", "b", "c"):
        log.add("t", action)
        now[0] += 10
    assert [e["action"] for e in log.entries(since=1_010, until=1_020)] == ["b", "c"]
