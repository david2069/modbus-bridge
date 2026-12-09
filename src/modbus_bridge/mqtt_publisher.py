"""Home Assistant MQTT Discovery messages, built from the REST API's JSON (design D8).

Everything here is pure: it turns the API's device detail and points into MQTT
messages. The network side is in ``mqtt.py``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from typing import Any

DISCOVERY_PREFIX = "homeassistant"
DEFAULT_PREFIX = "modbus_bridge"
ONLINE = "online"
OFFLINE = "offline"
#: Home Assistant announces its own start on this topic (MQTT birth message).
HA_STATUS_TOPIC = f"{DISCOVERY_PREFIX}/status"
REPO_URL = "https://github.com/david2069/modbus-bridge"


def _origin() -> dict[str, str]:
    """Who sent the discovery config, for Home Assistant's MQTT info."""
    try:
        return {"name": "Modbus Connection Bridge", "sw_version": version("modbus-bridge"),
                "support_url": REPO_URL}  # fmt: skip
    except PackageNotFoundError:
        return {"name": "Modbus Connection Bridge", "support_url": REPO_URL}


ORIGIN = _origin()

#: SunSpec unit spelling to Home Assistant's. Units not listed are passed on as they are.
HA_UNITS: dict[str, str] = {
    "W": "W",
    "kW": "kW",
    "Wh": "Wh",
    "kWh": "kWh",
    "WH": "Wh",
    "VA": "VA",
    "Var": "var",
    "VAr": "var",
    "V": "V",
    "A": "A",
    "Ah": "Ah",
    "AH": "Ah",
    "Hz": "Hz",
    "Pct": "%",
    "%": "%",
    "C": "°C",
    "Secs": "s",
}

#: Home Assistant device class for each HA unit.
HA_DEVICE_CLASSES: dict[str, str] = {
    "W": "power",
    "kW": "power",
    "VA": "apparent_power",
    "var": "reactive_power",
    "V": "voltage",
    "A": "current",
    "Hz": "frequency",
    "°C": "temperature",
}

#: Decimals Home Assistant shows for each HA unit: Direct Connect's idea and values for SoC,
#: °C, V, W, ms, kWh and Hz (publish/entities.py, its #114: SoC was shown as 99.789474),
#: extended here to more units and to every %. Only a suggestion: the value sent is unchanged,
#: and a user's own setting in HA wins.
HA_PRECISION: dict[str, int] = {
    "%": 1, "°C": 1, "V": 1, "A": 1, "Ah": 1,
    "W": 0, "VA": 0, "var": 0, "Wh": 0, "s": 0,
    "kW": 2, "kWh": 2, "Hz": 2,
}  # fmt: skip

#: Models whose entities are enabled by default: measurements of inverters,
#: meters, storage, batteries and DERs. Entities of other models (settings,
#: curves) are created but disabled by default.
ENABLED_BY_DEFAULT_MODELS = frozenset(
    {101, 102, 103, 111, 112, 113, 124, 160, 201, 202, 203, 204}
    | {211, 212, 213, 214, 502, 701, 713, 714}
)

#: A Wh point whose name matches this counts energy over the device's life.
_LIFETIME_ENERGY = re.compile(r"^Tot|WhInj|WhAbs|WhIn$|WhOut$")


def slug(text: str) -> str:
    """``705.Crv[1].Pt[2].V`` gives ``m705_crv1_pt2_v``."""
    out = re.sub(r"[^0-9a-z]+", "_", text.lower()).strip("_")
    return f"m{out}" if out[:1].isdigit() else out


def model_id(key: str) -> int | None:
    """The SunSpec model of a point key, or ``None`` for a ``raw.`` or ``label.`` key."""
    head = re.split(r"[.#]", key, maxsplit=1)[0]
    return int(head) if head.isdigit() else None


def enabled_by_default(key: str) -> bool:
    """Labels and measurement models are enabled; raw readings and other models are not."""
    if key.startswith("label."):
        return True
    return model_id(key) in ENABLED_BY_DEFAULT_MODELS


def state_text(value: Any) -> str | None:
    """A point's JSON value as HA state text. ``None`` means unavailable."""
    if value is None:
        return None
    if isinstance(value, dict) and "names" in value:
        return ", ".join(value["names"]) or "none"
    if isinstance(value, dict) and "name" in value:
        if value["name"] == "UNKNOWN":
            return f"UNKNOWN ({value['value']})"
        return str(value["name"])
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


def _is_numeric(point: Mapping[str, Any]) -> bool:
    value = point.get("value")
    if isinstance(value, dict):
        return False
    sunspec_type = point.get("type") or ""
    if sunspec_type == "rule":
        # A rule's output is a number when the rule gives it units.
        return point.get("options") is None and bool(point.get("units"))
    return sunspec_type.startswith(("int", "uint", "acc", "float", "sunssf"))


def sensor_classes(point: Mapping[str, Any]) -> dict[str, str]:
    """Unit, device class and state class for one point, as discovery fields."""
    if point.get("options") is not None:
        return {"device_class": "enum", "options": [str(o) for o in point["options"]]}
    if not _is_numeric(point):
        return {}
    fields: dict[str, str] = {}
    units = point.get("units")
    ha_unit = HA_UNITS.get(units, units) if units else None
    if ha_unit:
        fields["unit_of_measurement"] = ha_unit
    if ha_unit in HA_PRECISION:
        fields["suggested_display_precision"] = HA_PRECISION[ha_unit]
    name = point.get("name", "")
    sunspec_type = point.get("type") or ""
    if ha_unit in ("Wh", "kWh"):
        if (
            point.get("total")
            or sunspec_type.startswith("acc")
            or (
                not point.get("key", "").startswith(("raw.", "label."))
                and _LIFETIME_ENERGY.search(name)
            )
        ):
            fields["device_class"] = "energy"
            fields["state_class"] = "total_increasing"
            return fields
        fields["device_class"] = "energy_storage"
    elif ha_unit == "%" and name == "SoC":
        fields["device_class"] = "battery"
    elif ha_unit in HA_DEVICE_CLASSES:
        fields["device_class"] = HA_DEVICE_CLASSES[ha_unit]
    fields["state_class"] = "measurement"
    return fields


class IdentityError(ValueError):
    """The device has no Model 1 serial, so it cannot be given a stable identity,
    or it reports another serial than the one the publisher started with."""


@dataclass(frozen=True)
class Message:
    topic: str
    payload: str
    retain: bool = True


class DiscoveryPublisher:
    """Build the MQTT messages for one device from the API's JSON."""

    def __init__(self, detail: Mapping[str, Any], prefix: str = DEFAULT_PREFIX) -> None:
        identity = detail.get("identity") or {}
        serial = identity.get("serial")
        if not serial:
            raise IdentityError(
                f"Device {detail.get('id')!r} has no Model 1 serial (SN); "
                "it cannot be given a stable Home Assistant identity"
            )
        self.prefix = prefix
        self.serial = serial
        self.device_id = slug(serial)
        self.base = f"{prefix}/{self.device_id}"
        self.availability_topic = f"{self.base}/availability"
        self.device = self._device_info(identity)

    def _device_info(self, identity: Mapping[str, Any]) -> dict[str, Any]:
        maker = identity.get("manufacturer") or "SunSpec"
        model = identity.get("model") or "device"
        return {
            "identifiers": [f"{self.prefix}_{self.device_id}"],
            "name": f"{maker} {model} {self.serial[-8:]}",
            "manufacturer": maker,
            "model": model,
            "serial_number": self.serial,
            **({"sw_version": identity["version"]} if identity.get("version") else {}),
        }

    def update_identity(self, identity: Mapping[str, Any]) -> bool:
        """Take a new identity of the same device; ``True`` if the HA device info changed.

        Another serial is refused: its data must never go out under this device's
        entities (rule 8).
        """
        serial = identity.get("serial")
        if serial != self.serial:
            raise IdentityError(
                f"The device now reports serial {serial!r}, but this publisher started "
                f"for {self.serial!r}; it stops rather than publish another device's data"
            )
        device = self._device_info(identity)
        if device == self.device:
            return False
        self.device = device
        return True

    def _topics(self, key: str) -> tuple[str, str, str, str]:
        point_slug = slug(key)
        unique_id = f"{self.prefix}_{self.device_id}_{point_slug}"
        return (
            unique_id,
            f"{DISCOVERY_PREFIX}/sensor/{unique_id}/config",
            f"{self.base}/{point_slug}/state",
            f"{self.base}/{point_slug}/available",
        )

    def discovery(self, point: Mapping[str, Any]) -> Message:
        key = point["key"]
        unique_id, config_topic, state_topic, available_topic = self._topics(key)
        label = point.get("label") or point["name"]
        path = key.split(".", 1)[1]
        name = label if path == point["name"] else f"{label} ({path})"
        payload: dict[str, Any] = {
            "unique_id": unique_id,
            "name": name,
            "state_topic": state_topic,
            "availability": [
                {"topic": self.availability_topic},
                {"topic": available_topic},
            ],
            "availability_mode": "all",
            "device": self.device,
            "origin": ORIGIN,
            "enabled_by_default": enabled_by_default(key),
            **sensor_classes(point),
        }
        if model_id(key) == 1:
            payload["entity_category"] = "diagnostic"
        return Message(config_topic, json.dumps(payload, ensure_ascii=False))

    def entity(self, point: Mapping[str, Any]) -> dict[str, Any]:
        """One row of the web page's Home Assistant view: what HA is sent for this point."""
        config = json.loads(self.discovery(point).payload)
        return {
            "key": point["key"],
            "name": config["name"],
            "unique_id": config["unique_id"],
            "component": "sensor",
            "config_topic": self.discovery(point).topic,
            "state_topic": config["state_topic"],
            "available_topic": config["availability"][1]["topic"],
            "device_class": config.get("device_class"),
            "state_class": config.get("state_class"),
            "unit": config.get("unit_of_measurement"),
            "precision": config.get("suggested_display_precision"),
            "options": config.get("options"),
            "category": config.get("entity_category"),
            "enabled_by_default": config["enabled_by_default"],
            "state": state_text(point.get("value")),
        }

    def state(self, point: Mapping[str, Any]) -> list[Message]:
        """The availability and, if available, the value of one point."""
        _, _, state_topic, available_topic = self._topics(point["key"])
        text = state_text(point.get("value"))
        if text is None:
            return [Message(available_topic, OFFLINE)]
        return [Message(state_topic, text), Message(available_topic, ONLINE)]

    def remove(self, key: str) -> list[Message]:
        """Delete a point's entity in HA (an empty config) and clear its retained topics."""
        _, config_topic, state_topic, available_topic = self._topics(key)
        return [Message(config_topic, ""), Message(state_topic, ""), Message(available_topic, "")]

    # Last Command and Last Command Result (#51 part C), as franklinwh-direct-connect-bridge
    # c6ca447 publish/entities.py: one retained JSON topic behind two sensors. They have no
    # availability, as the bridge's own device (bridge_device.py): a record of the last
    # command stays readable while the device is down.
    COMMAND_ENTITIES = (
        ("last_command", "Last Command", "command", "mdi:console-line",
         "{{ {'time': value_json.time, 'source': value_json.source} | tojson }}"),
        ("last_command_result", "Last Command Result", "message", "mdi:clipboard-check-outline",
         "{{ {'result': value_json.result, 'detail': value_json.detail,"
         " 'time': value_json.result_time} | tojson }}"),
    )  # fmt: skip

    @property
    def command_topic(self) -> str:
        return f"{self.base}/last_command"

    def _command_config_topic(self, key: str) -> str:
        return f"{DISCOVERY_PREFIX}/sensor/{self.prefix}_{self.device_id}_{key}/config"

    def command_configs(self) -> list[Message]:
        """The two sensors' discovery configs."""
        messages = []
        for key, name, value_key, icon, attributes in self.COMMAND_ENTITIES:
            payload = {
                "unique_id": f"{self.prefix}_{self.device_id}_{key}",
                "name": name,
                "state_topic": self.command_topic,
                "value_template": f"{{{{ value_json.{value_key} }}}}",
                "json_attributes_topic": self.command_topic,
                "json_attributes_template": attributes,
                "icon": icon,
                "device": self.device,
                "origin": ORIGIN,
            }
            messages.append(Message(self._command_config_topic(key), json.dumps(payload)))
        return messages

    def command_state(self, payload: Mapping[str, Any]) -> list[Message]:
        """The Last Command payload, retained."""
        return [Message(self.command_topic, json.dumps(dict(payload), ensure_ascii=False))]

    def command_entities(self, payload: Mapping[str, Any] | None) -> list[dict[str, Any]]:
        """The web page's Home Assistant view rows for the two sensors."""
        rows = []
        for message in self.command_configs():
            config = json.loads(message.payload)
            key = config["unique_id"].removeprefix(f"{self.prefix}_{self.device_id}_")
            value_key = next(e[2] for e in self.COMMAND_ENTITIES if e[0] == key)
            rows.append({
                "key": key, "name": config["name"], "unique_id": config["unique_id"],
                "component": "sensor", "config_topic": message.topic,
                "state_topic": config["state_topic"], "available_topic": None,
                "device_class": None, "state_class": None, "unit": None, "precision": None,
                "options": None, "category": None, "enabled_by_default": True,
                "state": None if payload is None else payload.get(value_key),
            })  # fmt: skip
        return rows

    @property
    def config_filter(self) -> str:
        """The topic filter that matches every sensor config, ours and others'."""
        return f"{DISCOVERY_PREFIX}/sensor/+/config"

    def stale(
        self,
        retained: Mapping[str, str],
        points: Mapping[str, Mapping[str, Any]],
        commands: bool = False,
    ) -> list[tuple[str, list[Message]]]:
        """Removals for retained configs of this device that ``points`` no longer has.

        A config is ours only if its device identifiers are ours; a topic that merely
        starts like ours may belong to another device. Its own state and point
        availability topics are cleared too; the device-wide one never is.
        """
        current = {self._topics(key)[1] for key in points}
        if commands:  # Last Command's two configs are kept while it has a control log
            current |= {m.topic for m in self.command_configs()}
        found = []
        for topic, payload in sorted(retained.items()):
            if topic in current:
                continue
            try:
                config = json.loads(payload)
                if config["device"]["identifiers"] != self.device["identifiers"]:
                    continue
            except (ValueError, TypeError, KeyError):
                continue
            topics = [topic, config.get("state_topic")]
            for entry in config.get("availability") or []:
                if isinstance(entry, dict) and entry.get("topic") != self.availability_topic:
                    topics.append(entry.get("topic"))
            messages = [Message(t, "") for t in topics if isinstance(t, str) and t]
            found.append((str(config.get("unique_id") or topic), messages))
        return found

    def snapshot(self, points: Mapping[str, Mapping[str, Any]]) -> Iterator[Message]:
        """Everything for a full snapshot: discovery, states, then device online."""
        for point in points.values():
            yield self.discovery(point)
        for point in points.values():
            yield from self.state(point)
        yield Message(self.availability_topic, ONLINE)

    def online(self) -> Message:
        return Message(self.availability_topic, ONLINE)

    def offline(self) -> Message:
        return Message(self.availability_topic, OFFLINE)


@dataclass(frozen=True)
class Event:
    event: str
    id: str | None
    data: str


class SseParser:
    """Parse server-sent event lines, given one at a time without line endings."""

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self._event = "message"
        self._id: str | None = None
        self._data: list[str] = []

    def feed(self, line: str) -> Event | None:
        """Return an event when ``line`` completes one, else ``None``."""
        if line == "":
            done = Event(self._event, self._id, "\n".join(self._data)) if self._data else None
            self._reset()
            return done
        if line.startswith(":"):
            return None  # a comment, e.g. keep-alive
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            self._event = value
        elif field == "id":
            self._id = value
        elif field == "data":
            self._data.append(value)
        return None
