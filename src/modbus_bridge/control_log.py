"""The control log (#51): every write, refusal and client action, in SQLite.

Modelled on franklinwh-modbus-bridge c7059a3 ``store/modbus_audit.py`` (#342: each
write as sent and as answered, 90 days and 200,000 rows) and franklinwh-direct-connect-
bridge c6a577c ``db.py`` ``control_log`` (ts, gateway, source, action, detail, result)
(MIT). Unlike both, a row that cannot be saved stops the action: nothing is sent to the
device without its row on disk first.

One database per settings folder, ``modbus-bridge.db``, shared by the devices. A device's
older ``control-<id>.jsonl`` is imported once and left as it is.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import logbuffer

DB_FILE = "modbus-bridge.db"
#: Rows kept: 90 days, and at most this many (franklinwh-modbus-bridge's limits).
RETENTION_S = 90 * 86400
MAX_ROWS = 200_000
#: Fields with a column of their own, so they can be filtered and exported.
COLUMNS = ("source", "slug", "address", "values", "reply", "exception_code")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS control_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    device TEXT NOT NULL,
    who TEXT NOT NULL,
    action TEXT NOT NULL,
    source TEXT,
    slug TEXT,
    address INTEGER,
    "values" TEXT,
    reply TEXT,
    exception_code INTEGER,
    fields TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_control_log_device_ts ON control_log (device, ts);
CREATE TABLE IF NOT EXISTS imported_files (path TEXT PRIMARY KEY, ts REAL NOT NULL);
"""


def _time(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat(timespec="milliseconds")


def _ts(text: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(text)).timestamp()
    except ValueError:
        return None


class ControlLog:
    """One device's rows in the settings folder's database."""

    def __init__(self, folder: Path, device_id: str, *, clock=time.time) -> None:
        self.path = Path(folder) / DB_FILE
        self.legacy = Path(folder) / f"control-{device_id}.jsonl"
        self.device_id = device_id
        self._clock = clock
        self._imported = False

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA synchronous=FULL")  # committed means on disk
        conn.executescript(_SCHEMA)
        if not self._imported:
            self._import(conn)
            self._imported = True
        return conn

    def _import(self, conn: sqlite3.Connection) -> None:
        """The device's ``control-<id>.jsonl`` from before #51, once; the file is kept."""
        key = str(self.legacy.resolve())
        if not self.legacy.is_file():
            return
        if conn.execute("SELECT 1 FROM imported_files WHERE path = ?", (key,)).fetchone():
            return
        rows = []
        for line in self.legacy.read_text().splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            ts = _ts(entry.pop("time", None)) or 0.0
            who, action = str(entry.pop("who", "")), str(entry.pop("action", ""))
            rows.append(self._row(ts, who, action, entry))
        with conn:
            conn.executemany(_INSERT, rows)
            conn.execute("INSERT INTO imported_files VALUES (?, ?)", (key, self._clock()))

    def _row(self, ts: float, who: str, action: str, fields: dict[str, Any]) -> tuple:
        own = {k: fields.pop(k) for k in COLUMNS if k in fields}
        values, slug = own.get("values"), own.get("slug")
        if slug is not None and not isinstance(slug, str):  # a malformed request's, as sent
            slug = json.dumps(slug, ensure_ascii=False, default=str)
        return (
            ts, self.device_id, who, action, own.get("source"), slug,
            own.get("address"), None if values is None else json.dumps(values),
            own.get("reply"), own.get("exception_code"),
            json.dumps(fields, ensure_ascii=False, default=str),
        )  # fmt: skip

    def add(self, who: str, action: str, **fields: Any) -> dict[str, Any]:
        """Add one row and wait until it is on disk, then apply the retention.

        Raises ``OSError`` if it cannot be saved, as the file log did."""
        ts = self._clock()
        try:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(_INSERT, self._row(ts, who, action, dict(fields)))
                    conn.execute("DELETE FROM control_log WHERE ts < ?", (ts - RETENTION_S,))
                    conn.execute(
                        "DELETE FROM control_log WHERE id <= "
                        "(SELECT id FROM control_log ORDER BY id DESC LIMIT 1 OFFSET ?)",
                        (MAX_ROWS,),
                    )
            finally:
                conn.close()
        except sqlite3.Error as err:
            raise OSError(f"{type(err).__name__}: {err}") from err
        return {"time": _time(ts), "who": who, "action": action, **fields}

    def entries(
        self, since: float | None = None, until: float | None = None, limit: int | None = None
    ) -> list[dict]:
        """This device's rows, oldest first, as the file log gave them plus the new
        fields. ``since`` and ``until`` are Unix times, inclusive; ``limit`` keeps the
        newest rows."""
        query = "SELECT * FROM control_log WHERE device = ?"
        args: list[Any] = [self.device_id]
        if since is not None:
            query, args = query + " AND ts >= ?", [*args, since]
        if until is not None:
            query, args = query + " AND ts <= ?", [*args, until]
        if not self.path.exists() and not self.legacy.is_file():
            return []
        try:
            conn = self._connect()
            try:
                conn.row_factory = sqlite3.Row
                if limit is not None:
                    query = f"SELECT * FROM ({query} ORDER BY ts DESC, id DESC LIMIT ?)"
                    args = [*args, limit]
                rows = conn.execute(query + " ORDER BY ts, id", args).fetchall()
            finally:
                conn.close()
        except sqlite3.Error as err:
            raise OSError(f"{type(err).__name__}: {err}") from err
        out = []
        for row in rows:
            entry = {"time": _time(row["ts"]), "who": row["who"], "action": row["action"]}
            for key in COLUMNS:
                if row[key] is not None:
                    entry[key] = json.loads(row[key]) if key == "values" else row[key]
            entry.update(json.loads(row["fields"]))
            out.append(entry)
        return out


#: Export schema version (as franklinwh-modbus-bridge's /modbus-writes): bump when a
#: column changes.
SCHEMA_VERSION = 1
CSV_COLUMNS = ("time", "who", "source", "action", "slug", "address", "values", "reply",
               "exception_code", "before", "asked", "after", "confirmed", "status", "error",
               "detail")  # fmt: skip


def _masked(value: Any, known: Mapping[str, str]) -> Any:
    if isinstance(value, str):
        return logbuffer.mask(value, known)
    if isinstance(value, dict):
        return {k: _masked(v, known) for k, v in value.items()}
    if isinstance(value, list):
        return [_masked(v, known) for v in value]
    return value


def export(
    entries: list[dict[str, Any]],
    known: Mapping[str, str],
    filters: Mapping[str, Any],
    device_id: str,
    version: str,
    fmt: str,
) -> str:
    """The rows as CSV or JSON, with serials and IP addresses masked as the Logs export
    masks them (a trusted-network ``who`` names an address)."""
    rows = [_masked(entry, known) for entry in entries]
    if fmt == "json":
        head = {"schema_version": SCHEMA_VERSION, "bridge_version": version,
                "device": device_id, "exported": _time(time.time()),
                "filters": {k: v for k, v in filters.items() if v is not None},
                "count": len(rows), "masked": "serials and IP addresses"}  # fmt: skip
        return json.dumps({**head, "entries": rows}, indent=2, ensure_ascii=False) + "\n"
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([*CSV_COLUMNS, "other"])
    for row in rows:
        cells = [json.dumps(row[k]) if k == "values" and k in row else row.get(k, "")
                 for k in CSV_COLUMNS]  # fmt: skip
        other = {k: v for k, v in row.items() if k not in CSV_COLUMNS}
        writer.writerow([*cells, json.dumps(other, ensure_ascii=False) if other else ""])
    return buffer.getvalue()


_INSERT = (
    'INSERT INTO control_log (ts, device, who, action, source, slug, address, "values", '
    "reply, exception_code, fields) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
