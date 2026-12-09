"""The bridge's recent log lines in memory, for the web page's Logs tab.

Modelled on franklinwh-modbus-bridge 22a050b: ``main.py`` ``LogBufferHandler``
(a ring of entries with time, level, logger name, message and gateway id),
``api/admin.py`` ``GET /logs`` and ``support/log_export.py`` (the export, with
serials and IP addresses masked) (MIT). With ``--settings``, the lines also go to the
database (logstore.py, #56), as both siblings keep them, so they survive a restart.
"""

from __future__ import annotations

import collections
import datetime as dt
import json
import logging
import re
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from .mqtt_publisher import slug

if TYPE_CHECKING:
    from .logstore import LogStore

#: Lines kept. FranklinWH Modbus Bridge keeps 500 in memory and the rest in its database; with no
#: database here, the Logs tab's own limit (2000, logs_tab.js) is kept in memory.
SIZE = 2000
#: "Device <id>: …" names the device, as FranklinWH Modbus Bridge's "Gateway <id>:".
#: Only this strict form: a looser guess filed "Gateway demo started (MOCK)" under a
#: made-up id (FranklinWH Modbus Bridge 0.2.40).
_DEVICE_PREFIX = re.compile(r"Device ([A-Za-z0-9_.-]+):")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
SERIAL, IP = "<SERIAL>", "<IP>"
SCHEMA_VERSION = 1


class LogBuffer(logging.Handler):
    """A ring of the latest log entries."""

    def __init__(self, size: int = SIZE) -> None:
        super().__init__()
        self.entries: collections.deque[dict[str, Any]] = collections.deque(maxlen=size)
        self.total = 0
        self.store: LogStore | None = None

    def attach(self, store: LogStore) -> None:
        """Save lines to ``store`` from now on: the lines already here first, and show the
        newest saved before them, so the tab keeps lines from before a restart."""
        current = list(self.entries)
        older = store.lines(self.entries.maxlen)  # read first: the writer may run at once
        for entry in current:
            store.put(entry)
        self.entries.clear()
        self.entries.extend([*older, *current])
        self.store = store

    def emit(self, record: logging.LogRecord) -> None:
        # A secret goes to the console only, never to the Logs tab (MB #460).
        if getattr(record, "console_only", False):
            return
        try:
            message = record.getMessage()
            if record.exc_info and record.exc_text is None:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                message = f"{message}\n{record.exc_text}"
            found = _DEVICE_PREFIX.match(message)
            entry = {
                "ts": record.created,
                "level": record.levelname,
                "name": record.name,
                "message": message,
                "device": getattr(record, "device_id", "") or (found.group(1) if found else ""),
            }
            self.entries.append(entry)
            self.total += 1
            if self.store is not None:
                self.store.put(entry)
        except Exception:  # noqa: BLE001 - a log handler must never raise
            self.handleError(record)

    def lines(self, limit: int = SIZE) -> list[dict[str, Any]]:
        """Oldest first, as FranklinWH Modbus Bridge's ``GET /logs`` returns them."""
        return list(self.entries)[-limit:]

    def saved(self) -> list[dict[str, Any]]:
        """Every line kept: the database's with a store, else the memory ring's."""
        if self.store is None:
            return self.lines()
        self.store.flush()
        return self.store.lines()


def install(level: int | str) -> LogBuffer:
    """Add one buffer to the root logger (once), at the bridge's log level."""
    root = logging.getLogger()
    for handler in root.handlers:
        if isinstance(handler, LogBuffer):
            return handler
    buffer = LogBuffer()
    buffer.setLevel(level if isinstance(level, int) else level.upper())
    root.addHandler(buffer)
    return buffer


def mask(text: str, known: Mapping[str, str]) -> str:
    """Known serials and hosts first, in any case, then any IPv4 address except loopback.

    A subset of FranklinWH Modbus Bridge's ``support/log_export.py``, which also masks
    unknown serials, IPv6 and host names. Masking too much is safe; too little leaks (#16)."""
    for value in sorted(known, key=len, reverse=True):
        text = re.sub(re.escape(value), known[value], text, flags=re.IGNORECASE)
    return _IPV4.sub(lambda m: m.group(0) if m.group(0).startswith("127.") else IP, text)


def _serial_forms(serial: str) -> set[str]:
    """The serial as typed and as MQTT topics and unique ids spell it (``slug``), each
    with its last 8 characters."""
    forms = {serial, slug(serial).removeprefix("m") if serial[:1].isdigit() else slug(serial)}
    return {f for form in forms for f in (form, form[-8:] if len(form) > 8 else form)}


def known_identifiers(devices: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Each device's serial, in every form the bridge logs it, and host → its placeholder.

    A device may also give ``refused_serial``: the serial of another device that answered
    at its address."""
    known: dict[str, str] = {}
    for device in devices:
        for key in ("serial", "refused_serial"):
            serial = str(device.get(key) or "").strip()
            if len(serial) >= 4:
                known.update(dict.fromkeys(_serial_forms(serial), SERIAL))
        host = str(device.get("host") or "").strip()
        if len(host) >= 3 and not host.startswith("127.") and host != "localhost":
            known[host] = IP
    return known


def select(
    lines: Iterable[Mapping[str, Any]],
    *,
    level: str | None = None,
    source: str | None = None,
    device: str | None = None,
    search: str | None = None,
) -> list[Mapping[str, Any]]:
    """The Logs tab's filter, as logs_tab.js applies it."""
    out = []
    for line in lines:
        if level and line["level"] != level:
            continue
        if source and line["name"] != source:
            continue
        if device and line.get("device") != device and f"Device {device}" not in line["message"]:
            continue
        if search and search.lower() not in line["message"].lower():
            continue
        out.append(line)
    return out


def _local(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def export(
    lines: list[Mapping[str, Any]],
    known: Mapping[str, str],
    filters: Mapping[str, Any],
    version: str,
    fmt: str,
) -> str:
    """The lines as text or JSON, serials and IP addresses masked."""
    rows = [
        {"ts": line["ts"], "time": _local(line["ts"]), "level": line["level"],
         "source": line["name"], "device": line.get("device") or "",
         "message": mask(line["message"], known)}
        for line in lines
    ]  # fmt: skip
    head = {"schema_version": SCHEMA_VERSION, "bridge_version": version,
            "exported": _local(dt.datetime.now().timestamp()),
            "filters": {k: v for k, v in filters.items() if v}, "count": len(rows),
            "masked": "serials and IP addresses"}  # fmt: skip
    if fmt == "json":
        return json.dumps({**head, "logs": rows}, indent=2, ensure_ascii=False) + "\n"
    filters_text = json.dumps(head["filters"])
    out = [
        f"# Modbus Connection Bridge (modbus-bridge) {version} log, exported {head['exported']}",
        f"# {len(rows)} lines; filters: {filters_text}; serials and IP addresses masked",
    ]
    out += [f"{r['time']} {r['level']:<8} {r['source']}: {r['message']}" for r in rows]
    return "\n".join(out) + "\n"
