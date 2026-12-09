"""The bridge's own Home Assistant device: "Bridge problem" and "Bridge heartbeat".

Modelled on franklinwh-modbus-bridge 22a050b ``publish/bridge_device.py`` (its #324;
shapes agreed with franklinwh-direct-connect-bridge, its #286) (MIT). The sensor names,
classes and state topics match; the problem payload, object ids and device identifier
differ from that shape (#45):

- **Bridge heartbeat:** sensor, device_class timestamp, diagnostic. Retained ISO 8601
  UTC time at ``<prefix>/bridge/heartbeat``, sent every minute, but only after the
  bridge's API has answered. A stopped or hung bridge therefore shows an old time,
  which Home Assistant can alert on (the gap flagged in the gap analysis, Summary 4).
- **Bridge problem:** binary_sensor, device_class problem, diagnostic. Retained JSON
  ``{problem, open, devices[]}`` at ``<prefix>/bridge/problem``: on while any device
  is unreachable, refused or failing (a pause by the user is shown, not a problem).

Neither has an availability topic, so both stay readable while a device or the
bridge is down. The device is one per bridge (per topic prefix), beside the
per-device ones, so a problem shows even for a device that never answered.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterable, Mapping
from typing import Any

from .mqtt_publisher import DISCOVERY_PREFIX, ORIGIN, Message

#: How often the heartbeat is sent, in seconds.
HEARTBEAT_SECONDS = 60.0
#: Most devices carried in the problem's attributes; HA keeps attributes in its database.
MAX_DEVICES = 20


def heartbeat_topic(prefix: str) -> str:
    return f"{prefix}/bridge/heartbeat"


def problem_topic(prefix: str) -> str:
    return f"{prefix}/bridge/problem"


def device_block(prefix: str) -> dict[str, Any]:
    return {
        "identifiers": [f"{prefix}_bridge"],
        "name": "Modbus Connection Bridge",
        "manufacturer": "Modbus Connection Bridge",
        "model": "MBCB (modbus-bridge)",
        **({"sw_version": ORIGIN["sw_version"]} if "sw_version" in ORIGIN else {}),
    }


def discovery(prefix: str) -> list[Message]:
    """The two configs, retained."""
    device = device_block(prefix)
    problem = {
        "unique_id": f"{prefix}_bridge_problem",
        "name": "Bridge problem",
        "device_class": "problem",
        "entity_category": "diagnostic",
        "state_topic": problem_topic(prefix),
        "value_template": "{{ 'ON' if value_json.problem else 'OFF' }}",
        "json_attributes_topic": problem_topic(prefix),
        "device": device,
        "origin": ORIGIN,
    }
    heartbeat = {
        "unique_id": f"{prefix}_bridge_heartbeat",
        "name": "Bridge heartbeat",
        "device_class": "timestamp",
        "entity_category": "diagnostic",
        "state_topic": heartbeat_topic(prefix),
        "device": device,
        "origin": ORIGIN,
    }
    return [
        Message(f"{DISCOVERY_PREFIX}/binary_sensor/{prefix}_bridge/problem/config",
                json.dumps(problem, ensure_ascii=False)),
        Message(f"{DISCOVERY_PREFIX}/sensor/{prefix}_bridge/heartbeat/config",
                json.dumps(heartbeat, ensure_ascii=False)),
    ]  # fmt: skip


def device_state(summary: Mapping[str, Any]) -> tuple[str, str | None]:
    """The same states as the web page's device bar (``stateOf``)."""
    if summary.get("paused"):
        return "paused", None
    if summary.get("refused"):
        return "refused", str(summary["refused"])
    if not summary.get("ready"):
        return "not ready", summary.get("last_error")
    if summary.get("last_error"):
        return "failing", str(summary["last_error"])
    return "live", None


def problem_payload(devices: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = []
    for summary in devices:
        state, why = device_state(summary)
        rows.append({"device": summary.get("id"), "state": state, "why": why})
    bad = [r for r in rows if r["state"] in ("refused", "not ready", "failing")]
    return {"problem": bool(bad), "open": len(bad), "devices": rows[:MAX_DEVICES]}


def messages(
    prefix: str, devices: list[Mapping[str, Any]], now: dt.datetime | None = None
) -> list[Message]:
    """The problem and the heartbeat, after the API has answered with ``devices``."""
    now = now or dt.datetime.now(dt.UTC)
    return [
        Message(problem_topic(prefix), json.dumps(problem_payload(devices), ensure_ascii=False)),
        Message(heartbeat_topic(prefix), now.replace(microsecond=0).isoformat()),
    ]
