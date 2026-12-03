"""Which devices one bridge serves (queue step Q5).

Either the single-device options (``--device-host`` and the rest) or a JSON
file given with ``--devices``::

    {"devices": [
      {"id": "agate", "host": "192.0.2.10", "port": 502, "unit": 1,
       "pics": "pics.json", "quirk_off": ["some-quirk"]},
      {"id": "inverter", "host": "192.0.2.11"}
    ]}

Anything unclear is refused at start, never guessed (rule 8).
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_PORT = 502
DEFAULT_UNIT = 1
SINGLE_OPTIONS = ("device_host", "device_port", "unit", "device_id", "pics")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_KEYS = {"id", "host", "port", "unit", "pics", "quirk_off"}


class DevicesError(ValueError):
    """The devices file or the device options are wrong."""


@dataclass(frozen=True)
class DeviceConfig:
    id: str
    host: str
    port: int = DEFAULT_PORT
    unit: int = DEFAULT_UNIT
    pics: Path | None = None
    quirk_off: tuple[str, ...] = ()

    @property
    def address(self) -> tuple[str, int]:
        """The Modbus server: devices with the same address share one connection."""
        return (self.host, self.port)


def _integer(value: Any, name: str, where: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise DevicesError(f"{where}: {name} must be a whole number from {low} to {high}")
    return value


def _device(item: Any, n: int, folder: Path) -> DeviceConfig:
    where = f"device {n}"
    if not isinstance(item, dict):
        raise DevicesError(f"{where}: must be an object")
    unknown = sorted(set(item) - _KEYS)
    if unknown:
        raise DevicesError(f"{where}: unknown key(s) {', '.join(unknown)}")
    device_id = item.get("id")
    if not isinstance(device_id, str) or not _ID.match(device_id):
        raise DevicesError(
            f"{where}: id must be 1 to 64 letters, digits, '_' or '-' (got {device_id!r})"
        )
    where = f"device {device_id!r}"
    host = item.get("host")
    if not isinstance(host, str) or not host:
        raise DevicesError(f"{where}: host is required")
    pics = item.get("pics")
    if pics is not None and (not isinstance(pics, str) or not pics):
        raise DevicesError(f"{where}: pics must be a file path")
    off = item.get("quirk_off", [])
    if not isinstance(off, list) or not all(isinstance(q, str) and q for q in off):
        raise DevicesError(f"{where}: quirk_off must be a list of quirk ids")
    return DeviceConfig(
        id=device_id,
        host=host,
        port=_integer(item.get("port", DEFAULT_PORT), "port", where, 1, 65535),
        unit=_integer(item.get("unit", DEFAULT_UNIT), "unit", where, 0, 255),
        pics=(folder / pics) if pics else None,
        quirk_off=tuple(off),
    )


def load_devices(path: Path) -> list[DeviceConfig]:
    """The devices in ``path``; a relative ``pics`` is read from the file's folder."""
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as err:
        raise DevicesError(f"{path} is not valid JSON: {err}") from err
    if not isinstance(data, dict) or set(data) != {"devices"}:
        raise DevicesError(f'{path} must hold one key, "devices"')
    items = data["devices"]
    if not isinstance(items, list) or not items:
        raise DevicesError(f"{path}: devices must be a list of at least one device")
    devices = [_device(item, n, path.parent) for n, item in enumerate(items, start=1)]
    _check_unique(devices)
    return devices


def _check_unique(devices: list[DeviceConfig]) -> None:
    ids: set[str] = set()
    units: dict[tuple[str, int, int], str] = {}
    for device in devices:
        if device.id in ids:
            raise DevicesError(f"device id {device.id!r} is given twice")
        ids.add(device.id)
        key = (*device.address, device.unit)
        if key in units:
            raise DevicesError(
                f"devices {units[key]!r} and {device.id!r} are the same device "
                f"({device.host}:{device.port} unit {device.unit})"
            )
        units[key] = device.id


def from_args(args: argparse.Namespace) -> list[DeviceConfig]:
    """The devices from ``--devices``, or the one device from the single-device options."""
    given = [name for name in SINGLE_OPTIONS if getattr(args, name) is not None]
    if args.devices is not None:
        if given:
            options = ", ".join("--" + name.replace("_", "-") for name in given)
            raise DevicesError(f"--devices cannot be used with {options}")
        return load_devices(args.devices)
    if args.device_host is None:
        raise DevicesError("give --device-host, or --devices with a devices file")
    unit = DEFAULT_UNIT if args.unit is None else args.unit
    return [
        DeviceConfig(
            id=args.device_id or f"unit{unit}",
            host=args.device_host,
            port=DEFAULT_PORT if args.device_port is None else args.device_port,
            unit=unit,
            pics=args.pics,
        )
    ]
