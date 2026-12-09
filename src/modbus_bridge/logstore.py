"""The Logs tab's lines in the database, so they survive a restart (#56).

Modelled on franklinwh-direct-connect-bridge 902d312 ``db.py`` ``app_logs`` (ts, level,
level_no, name, message; the newest 50,000 rows, trimmed every 500 writes) and
franklinwh-modbus-bridge f1e50de ``store/db.py`` ``logs`` (lines queued and written by a
background flusher) (MIT). Direct Connect's is the newer, so its limit is kept; there is
no age limit.

A log call only queues the line; one writer thread puts the queue into SQLite, so logging
never waits for the disk and never blocks the event loop. The table lives in the settings
folder's ``modbus-bridge.db``, beside the control log.
"""

from __future__ import annotations

import logging
import queue
import sqlite3
import sys
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .control_log import DB_FILE

#: Rows kept, and how often the table is trimmed (Direct Connect's _APP_LOG_CAP).
CAP = 50_000
TRIM_EVERY = 500

_SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    level TEXT NOT NULL,
    level_no INTEGER NOT NULL,
    name TEXT,
    message TEXT,
    device TEXT
);
CREATE INDEX IF NOT EXISTS ix_logs_ts ON logs (ts);
"""


class LogStore:
    """The ``logs`` table, written by one background thread."""

    def __init__(self, folder: Path, cap: int = CAP, trim_every: int = TRIM_EVERY) -> None:
        self.path = Path(folder) / DB_FILE
        self.cap, self.trim_every = cap, trim_every
        self.error: str | None = None
        self._queue: queue.SimpleQueue[Any] = queue.SimpleQueue()
        self._writes = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:  # fail at start, not in the thread, if it cannot be opened
            self._connect().close()
        except sqlite3.Error as err:
            raise OSError(f"{self.path}: {type(err).__name__}: {err}") from err
        self._thread = threading.Thread(target=self._run, name="logstore", daemon=True)
        self._thread.start()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")  # readers do not wait for the writer
        conn.executescript(_SCHEMA)
        return conn

    def put(self, entry: Mapping[str, Any]) -> None:
        """Queue one line (a LogBuffer entry). Never blocks, never raises."""
        self._queue.put(dict(entry))

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until every line queued so far is written."""
        done = threading.Event()
        self._queue.put(done)
        return done.wait(timeout)

    def close(self, timeout: float = 10.0) -> None:
        """Write what is queued, then stop the writer."""
        self._queue.put(None)
        self._thread.join(timeout)

    def _run(self) -> None:
        conn = self._connect()
        try:
            while True:
                item = self._queue.get()
                batch, markers, stop = [], [], False
                while True:
                    if item is None:
                        stop = True
                    elif isinstance(item, threading.Event):
                        markers.append(item)
                    else:
                        batch.append(item)
                    try:
                        item = self._queue.get_nowait()
                    except queue.Empty:
                        break
                if batch:
                    self._write(conn, batch)
                for marker in markers:
                    marker.set()
                if stop:
                    return
        finally:
            conn.close()

    def _write(self, conn: sqlite3.Connection, batch: list[dict[str, Any]]) -> None:
        levels = logging.getLevelNamesMapping()
        rows = [
            (e["ts"], e["level"], levels.get(e["level"], 0), e.get("name"), e.get("message"),
             e.get("device") or "")
            for e in batch
        ]  # fmt: skip
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO logs (ts, level, level_no, name, message, device) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    rows,
                )
                before, self._writes = self._writes, self._writes + len(rows)
                if before // self.trim_every != self._writes // self.trim_every:
                    conn.execute(
                        "DELETE FROM logs WHERE id <= "
                        "(SELECT id FROM logs ORDER BY id DESC LIMIT 1 OFFSET ?)",
                        (self.cap,),
                    )
            self.error = None
        except sqlite3.Error as err:
            # Logging here could loop back into this store: say it once on the console.
            if self.error is None:
                print(f"Logs not saved to {self.path}: {err}", file=sys.stderr)
            self.error = f"{type(err).__name__}: {err}"

    def lines(self, limit: int | None = None) -> list[dict[str, Any]]:
        """The newest ``limit`` lines (all kept, without one), oldest first, in the
        LogBuffer's shape."""
        query = "SELECT ts, level, name, message, device FROM logs ORDER BY id DESC"
        args: tuple[Any, ...] = ()
        if limit is not None:
            query, args = query + " LIMIT ?", (limit,)
        conn = self._connect()
        try:
            rows = conn.execute(query, args).fetchall()
        finally:
            conn.close()
        return [
            {"ts": ts, "level": level, "name": name, "message": message, "device": device}
            for ts, level, name, message, device in reversed(rows)
        ]

    def count(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
        finally:
            conn.close()
