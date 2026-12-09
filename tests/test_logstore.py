"""Tests for #56: the Logs tab's lines in the database.

Test plan: docs/test-plans/56-logs-in-db.md. All values are made up."""

import logging
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_api import AUTH, client, service  # noqa: F401 (fixtures)
from test_logs import record

from modbus_bridge import logbuffer
from modbus_bridge.logstore import LogStore


def stored(store: LogStore) -> list[str]:
    store.flush()
    return [e["message"] for e in store.lines()]


# T1: write and read back


def test_lines_are_saved_in_order(tmp_path: Path) -> None:
    store = LogStore(tmp_path)
    for n, level in enumerate(("INFO", "WARNING", "ERROR")):
        store.put({"ts": 1000.0 + n, "level": level, "name": "x", "message": f"m{n}",
                   "device": "unit1"})  # fmt: skip
    assert stored(store) == ["m0", "m1", "m2"]
    first = store.lines()[0]
    assert (first["level"], first["name"], first["device"], first["ts"]) == (
        "INFO", "x", "unit1", 1000.0)  # fmt: skip
    conn = sqlite3.connect(tmp_path / "modbus-bridge.db")
    assert [r[0] for r in conn.execute("SELECT level_no FROM logs ORDER BY id")] == [20, 30, 40]
    conn.close()
    store.close()


# T2: the newest rows kept


def test_trim_keeps_the_newest(tmp_path: Path) -> None:
    store = LogStore(tmp_path, cap=5, trim_every=3)
    for n in range(10):
        store.put({"ts": float(n), "level": "INFO", "name": "x", "message": f"m{n}"})
        store.flush()
        assert store.count() <= 5 + 3 - 1
    assert stored(store)[-5:] == ["m5", "m6", "m7", "m8", "m9"]
    assert "m0" not in stored(store)
    store.close()


# T3: a restart keeps the lines from before; T9: close writes what is queued


def test_restart_shows_earlier_lines(tmp_path: Path) -> None:
    first = logbuffer.LogBuffer()
    first.attach(LogStore(tmp_path))
    first.emit(record("before restart 1"))
    first.emit(record("before restart 2"))
    first.store.close()  # the bridge stops: queued lines are written

    second = logbuffer.LogBuffer()
    second.emit(record("early in the new start"))  # before the store is attached
    second.attach(LogStore(tmp_path))
    assert [e["message"] for e in second.lines()] == [
        "before restart 1", "before restart 2", "early in the new start"]  # fmt: skip
    assert stored(second.store) == [
        "before restart 1", "before restart 2", "early in the new start"]  # fmt: skip
    assert not first.store._thread.is_alive()
    second.store.close()
    assert not second.store._thread.is_alive()


# T4: secrets are never saved


def test_console_only_lines_are_not_saved(tmp_path: Path) -> None:
    buf = logbuffer.LogBuffer()
    buf.attach(LogStore(tmp_path))
    buf.emit(record("secret: hunter2", console_only=True))
    buf.emit(record("plain"))
    assert stored(buf.store) == ["plain"]
    buf.store.close()


# T5: Export covers every saved line; T6: /logs says whether they are saved


def test_export_covers_more_than_the_view(client: TestClient, tmp_path: Path) -> None:  # noqa: F811
    buf = logbuffer.LogBuffer(size=3)
    buf.attach(LogStore(tmp_path))
    client.app.state.log_buffer = buf
    for n in range(10):
        buf.emit(record(f"line {n}"))
    assert len(buf.lines()) == 3
    text = client.get("/api/v1/logs/export", headers=AUTH).text
    assert all(f"line {n}" in text for n in range(10))
    body = client.get("/api/v1/logs", headers=AUTH).json()
    assert body["saved"] == {"cap": 50_000, "error": None}
    client.app.state.log_buffer = logbuffer.LogBuffer()
    assert client.get("/api/v1/logs", headers=AUTH).json()["saved"] is None
    buf.store.close()


# T7: a database that cannot be opened stops the start


def test_unopenable_database_is_an_oserror(tmp_path: Path) -> None:
    (tmp_path / "modbus-bridge.db").mkdir()
    with pytest.raises(OSError, match="modbus-bridge.db"):
        LogStore(tmp_path)


# T8: a failed write is said once and logging goes on


def test_write_failure_is_reported_once(tmp_path: Path, capsys) -> None:
    buf = logbuffer.LogBuffer()
    buf.attach(LogStore(tmp_path))
    buf.store.flush()  # the writer is running (it creates the table when it starts)
    conn = sqlite3.connect(tmp_path / "modbus-bridge.db")
    conn.execute("DROP TABLE logs")
    conn.commit()
    conn.close()
    for n in range(3):
        buf.emit(record(f"after the drop {n}", logging.WARNING))
    buf.store.flush()
    assert "no such table" in buf.store.error
    assert capsys.readouterr().err.count("Logs not saved to") == 1
    assert len(buf.lines()) == 3  # the tab still has them
    buf.store.close()


# T10: the page


def test_page_explains_where_lines_are_kept(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    assert "kept in the settings folder's database, also across restarts" in page
    assert "Start the bridge with --settings to keep them in a database." in page
