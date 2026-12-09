"""Writes to a device (queue step Q6a; design P2W, D10).

Three parts, kept apart from the poller:

* the **write list** (``write_sets/*.json``): which points may be written, with
  their range and source. Data, like the quirks;
* the **settings store** (``--settings DIR``): the per-device "Allow writes"
  setting saved from the web page, which takes precedence over ``--allow-writes``;
* the **control log** (``control_log.py``, ``modbus-bridge.db`` in the same folder):
  every write as sent and as answered, refusal and change of the setting. A write that
  cannot be logged is not sent (#51).

A value is checked, never changed (rule 8): nothing is clamped or rounded.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import Enum
from importlib.resources import files
from pathlib import Path
from typing import Any

from modbus_connection import ModbusError, ModbusUnit
from modbus_connection.decode import decode_int
from modbus_connection.model.sunspec import SunSpecModel

from . import sunspec_models
from .control_log import ControlLog
from .points import _field_name
from .quirks import WriteQuirk

FORMAT = "modbus-bridge/write-set"
VERSION = 1
SETTINGS_FORMAT = "modbus-bridge/settings"
SETTINGS_FILE = "settings.json"
#: A SunSpec scale factor register that is not set.
SF_NOT_SET = 0x8000


class WriteRefused(Exception):
    """A write, or a change of the setting, that is not made; ``status`` is the HTTP code."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class WriteFailed(Exception):
    """The device gave an error for a write. ``after`` is what it reads back now
    (``None`` if that read failed too): an error does not prove nothing changed."""

    def __init__(self, error: Exception, before: Any, after: Any, read_back: bool) -> None:
        super().__init__(str(error))
        self.error = error
        self.before = before
        self.after = after
        self.read_back = read_back


class WriteSetError(ValueError):
    """A write-set or settings file is not valid."""


@dataclass(frozen=True)
class Writable:
    key: str
    source: str
    min: float | None = None
    max: float | None = None


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load_write_set(path: Path | None = None) -> dict[str, Writable]:
    """The points that may be written. The shipped list unless ``path`` is given."""
    where = str(path) if path else "write_sets/sunspec.json"
    try:
        text = (
            path.read_text()
            if path
            else files("modbus_bridge").joinpath("write_sets/sunspec.json").read_text()
        )
        data = json.loads(text)
    except (OSError, ValueError) as err:
        raise WriteSetError(f"{where}: {err}") from err
    if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("version") != VERSION:
        raise WriteSetError(f"{where}: not a {FORMAT} version {VERSION} file")
    found: dict[str, Writable] = {}
    for n, item in enumerate(data.get("points") or [], 1):
        if not isinstance(item, dict) or set(item) - {"key", "source", "min", "max"}:
            raise WriteSetError(f"{where}: point {n}: unknown or missing keys")
        key, source = item.get("key"), item.get("source")
        if not isinstance(key, str) or not key or not isinstance(source, str) or not source:
            raise WriteSetError(f"{where}: point {n}: key and source are required")
        low, high = item.get("min"), item.get("max")
        for name, bound in (("min", low), ("max", high)):
            if bound is not None and not _number(bound):
                raise WriteSetError(f"{where}: {key}: {name} must be a number")
        if low is not None and high is not None and low > high:
            raise WriteSetError(f"{where}: {key}: min is above max")
        if key in found:
            raise WriteSetError(f"{where}: {key} is listed twice")
        found[key] = Writable(key, source, low, high)
    return found


def _parses(text: Any) -> bool:
    try:
        return isinstance(text, str) and datetime.fromisoformat(text).tzinfo is not None
    except ValueError:
        return False


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class SettingsStore:
    """``settings.json`` in the settings folder: per device, the saved "Allow writes"."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.path = folder / SETTINGS_FILE

    def load(self) -> dict[str, Any]:
        """The saved settings; a broken file is an error, never ignored (rule 8)."""
        if not self.path.exists():
            return {"format": SETTINGS_FORMAT, "version": 1, "devices": {}}
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError) as err:
            raise WriteSetError(f"{self.path}: {err}") from err
        devices = data.get("devices") if isinstance(data, dict) else None
        if data.get("format") != SETTINGS_FORMAT or not isinstance(devices, dict):
            raise WriteSetError(f"{self.path}: not a {SETTINGS_FORMAT} file")
        for device_id, saved in devices.items():
            allow = saved.get("allow_writes") if isinstance(saved, dict) else None
            if allow is not None and not (
                isinstance(allow, dict) and isinstance(allow.get("value"), bool)
            ):
                raise WriteSetError(f"{self.path}: device {device_id!r}: allow_writes is not valid")
            pause = saved.get("modbus_client") if isinstance(saved, dict) else None
            if pause is not None and not (
                isinstance(pause, dict)
                and set(pause) == {"until", "reason", "by", "since"}
                and (pause["until"] is None or _parses(pause["until"]))
            ):
                raise WriteSetError(f"{self.path}: device {device_id!r}: bad modbus_client")
        return data

    def allow_writes(self, device_id: str) -> dict[str, Any] | None:
        """The saved setting (``value``, ``by``, ``time``, ``reason``), or ``None``."""
        return (self.load()["devices"].get(device_id) or {}).get("allow_writes")

    def save_allow_writes(
        self, device_id: str, value: bool, who: str, reason: str | None
    ) -> dict[str, Any]:
        saved = {"value": value, "by": who, "time": _now(), "reason": reason}
        self._save(device_id, "allow_writes", saved)
        return saved

    def pause(self, device_id: str) -> dict[str, Any] | None:
        """The saved pause of the device's Modbus client (Q7a), or ``None``."""
        return (self.load()["devices"].get(device_id) or {}).get("modbus_client")

    def save_pause(self, device_id: str, pause: dict[str, Any] | None) -> None:
        self._save(device_id, "modbus_client", pause)

    def _save(self, device_id: str, key: str, value: Any) -> None:
        data = self.load()
        saved = data["devices"].setdefault(device_id, {})
        if value is None:
            saved.pop(key, None)
        else:
            saved[key] = value
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.replace(temporary, self.path)


@dataclass
class WriteAccess:
    """One device's write state: on or off, why, and where it is saved and logged."""

    allowed: bool
    source: str
    store: SettingsStore | None = None
    log: ControlLog | None = None


def resolve_access(device_id: str, allow_flag: bool, folder: Path | None) -> WriteAccess:
    """The saved setting takes precedence over ``--allow-writes`` (owner, 2026-12-04)."""
    if folder is None:
        if allow_flag:
            raise WriteSetError("--allow-writes needs --settings DIR, where every write is logged")
        return WriteAccess(False, "off: no --settings, so writes cannot be logged")
    store = SettingsStore(folder)
    log = ControlLog(folder, device_id)
    saved = store.allow_writes(device_id)
    if saved is not None:
        state = "on" if saved["value"] else "off"
        source = f"{state} (settings file, set by {saved['by']} at {saved['time']})"
        return WriteAccess(saved["value"], source, store, log)
    if allow_flag:
        return WriteAccess(True, "on (--allow-writes)", store, log)
    return WriteAccess(False, "off (default)", store, log)


def enum_value(value: Any, options: list[dict[str, Any]], key: str) -> int:
    """The number for an enum given by name or number; refused if not an option."""
    for option in options:
        if value == option["name"] or (
            isinstance(value, int) and not isinstance(value, bool) and value == option["value"]
        ):
            return int(option["value"])
    names = ", ".join(f"{o['name']} ({o['value']})" for o in options)
    raise WriteRefused(422, f"{key}: {value!r} is not one of {names}")


def check_number(value: Any, writable: Writable) -> float:
    """A number within the write list's range; nothing is clamped."""
    if not _number(value):
        raise WriteRefused(422, f"{writable.key}: the value must be a number")
    if writable.min is not None and value < writable.min:
        raise WriteRefused(422, f"{writable.key}: {value} is below the minimum {writable.min}")
    if writable.max is not None and value > writable.max:
        raise WriteRefused(422, f"{writable.key}: {value} is above the maximum {writable.max}")
    return value


def raw_for(
    value: float, exponent: int | None, *, count: int, signed: bool, nan: frozenset[int], key: str
) -> int:
    """The register value for ``value`` at the device's scale; refused unless exact.

    The encoder would round 50.4 to 50, and wrap -1 to 65535 (the "no value"
    marker), so both are refused here first (rule 8)."""
    step = 10.0 ** (exponent or 0)
    raw = round(value / step)
    if abs(raw * step - value) > 1e-9 * max(1.0, abs(value)):
        raise WriteRefused(
            422, f"{key}: {value} is not a whole step of {step:g} (the device's scale)"
        )
    bits = 16 * count
    low, high = (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1) if signed else (0, 2**bits - 1)
    if not low <= raw <= high:
        raise WriteRefused(422, f"{key}: {value} does not fit the register")
    if (raw & (2**bits - 1)) in nan:
        raise WriteRefused(422, f"{key}: {value} is the device's 'no value' marker")
    return raw


def _plain(value: Any) -> Any:
    """A read value as JSON: an enum as its number, nothing else changed."""
    if isinstance(value, Enum):
        return int(value.value)
    return value


SUNS = [0x5375, 0x6E53]


async def _check_base(unit: ModbusUnit, moved: SunSpecModel, quirk: WriteQuirk) -> None:
    """Refuse a write quirk the device does not bear out: SunSpec must be at its base."""
    marker = await unit.read_holding_registers(quirk.base, 2)
    (model_id,) = await unit.read_holding_registers(moved.address, 1)
    if list(marker) != SUNS or model_id != moved.model_id:
        raise WriteRefused(
            409, f"write quirk {quirk.id}: the device does not answer SunSpec model "
            f"{moved.model_id} at base {quirk.base}; nothing was written. Switch the quirk "
            "off (--quirk-off) if this device takes writes where it is read",
        )  # fmt: skip


def locate(chain: Sequence[SunSpecModel], key: str) -> tuple[SunSpecModel, dict[str, Any]]:
    """The model and the SunSpec point definition for a top-level point key."""
    prefix, _, name = key.partition(".")
    if not name or "." in name:
        raise WriteRefused(400, f"{key}: only a model's own points can be written")
    model_id, _, nth = prefix.partition("#")
    if not model_id.isdigit() or (nth and not nth.isdigit()):
        raise WriteRefused(400, f"{key}: not a point key")
    matches = [m for m in chain if m.model_id == int(model_id)]
    index = int(nth) - 1 if nth else 0
    definition = sunspec_models.definition(int(model_id))
    if not 0 <= index < len(matches) or definition is None:
        raise WriteRefused(400, f"{key}: model {prefix} is not on this device")
    points = [p for p in definition["group"]["points"] if p["name"] == name]
    if len(points) != 1:
        raise WriteRefused(400, f"{key}: no such point in model {model_id}")
    return matches[index], points[0]


class _Sending:
    """The unit, with each write request recorded just before it is sent (#51).

    ``on_send(address, values)`` gets the PDU address and the raw register values the
    request carries; if it raises, the request is not sent. Reads pass straight through."""

    def __init__(self, unit: ModbusUnit, on_send: Callable[[int, list[int]], None]) -> None:
        self._unit = unit
        self._on_send = on_send

    def __getattr__(self, name: str) -> Any:
        return getattr(self._unit, name)

    async def write_register(self, address: int, value: int) -> None:
        self._on_send(address, [int(value)])
        await self._unit.write_register(address, value)

    async def write_registers(self, address: int, values: list[int]) -> None:
        self._on_send(address, [int(v) for v in values])
        await self._unit.write_registers(address, values)


def reply_of(error: BaseException | None) -> dict[str, Any]:
    """The device's answer to a write, for the control log: ``ok``, or the error and,
    when the device sent a Modbus exception, its code."""
    if error is None:
        return {"reply": "ok"}
    code = getattr(error, "exception_code", None)
    reply = {"reply": f"{type(error).__name__}: {error}"}
    return {**reply, "exception_code": int(code)} if code is not None else reply


async def write_point(
    unit: ModbusUnit,
    chain: Sequence[SunSpecModel],
    writable: Writable,
    value: Any,
    *,
    dry: bool,
    before_write: Callable[[Any, Any, int, list[int]], None],
    base_address: int = 0,
    write_quirk: WriteQuirk | None = None,
) -> dict[str, Any]:
    """Check ``value``, write it with modbus-connection's model write, and read it back.

    The caller holds the poll lock. ``before_write(before, asked, address, values)`` is
    called as each request is sent, with its PDU address and raw values, to log it: if it
    raises, that request is not sent (#51). A write quirk
    writes at another SunSpec base; the value is still read back where it is polled."""
    key = writable.key
    model, point = locate(chain, key)
    if point.get("access") != "RW":
        raise WriteRefused(400, f"{key} is read-only in SunSpec model {model.model_id}")
    cls = sunspec_models.component_class(model.model_id)
    if cls is None:
        raise WriteRefused(400, f"{key}: no SunSpec definition for model {model.model_id}")
    component = cls(unit, model)
    target = model
    if write_quirk is not None and write_quirk.base != base_address:
        target = replace(model, address=model.address - base_address + write_quirk.base)
        await _check_base(unit, target, write_quirk)
    attrs = list(component.resolved_fields)
    field = _field_name(attrs, point["name"])
    resolved = component.resolved_fields[field]
    symbols = point.get("symbols")
    if symbols:
        asked: Any = enum_value(value, symbols, key)
        to_write: Any = asked
    else:
        asked = check_number(value, writable)
        exponent = None
        if resolved.scale_address is not None:
            (word,) = await unit.read_holding_registers(resolved.scale_address, 1)
            if word == SF_NOT_SET:
                raise WriteRefused(503, f"{key}: the device gives no scale factor")
            exponent = decode_int([word], signed=True)
        spec = resolved.field
        raw_for(asked, exponent, count=spec.count, signed=spec.signed, nan=spec.nan, key=key)
        to_write = asked
    await component.async_update()
    before = _plain(getattr(component, field))
    if dry:
        detail = f"{key} would be written {asked} (now {before}); nothing was sent"
        return {"ok": True, "dry": True, "confirmed": False, "before": before, "after": before,
                "detail": detail}  # fmt: skip
    writer = cls(_Sending(unit, lambda a, v: before_write(before, asked, a, v)), target)
    try:
        await writer.write(field, to_write)
    except ModbusError as err:
        try:
            await component.async_update()
        except ModbusError:
            raise WriteFailed(err, before, None, read_back=False) from err
        raise WriteFailed(err, before, _plain(getattr(component, field)), read_back=True) from err
    try:
        await component.async_update()
    except ModbusError as err:  # written, but not confirmed: never "nothing was written" (#12)
        detail = (f"{key} written {asked}, but it could not be read back "
                  f"({type(err).__name__}: {err}), so whether it changed is not known")  # fmt: skip
        return {"ok": True, "dry": False, "confirmed": False, "before": before, "after": None,
                "detail": detail}  # fmt: skip
    after = _plain(getattr(component, field))
    confirmed = after is not None and (
        after == asked if symbols else math.isclose(after, asked, rel_tol=1e-9, abs_tol=1e-9)
    )
    detail = (
        f"{key} written {asked} and read back"
        if confirmed
        else f"{key} written {asked}, but the device reads back {after}"
    )
    return {"ok": True, "dry": False, "confirmed": confirmed, "before": before, "after": after,
            "detail": detail}  # fmt: skip
