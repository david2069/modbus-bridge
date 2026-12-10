# MQTT and Home Assistant

The publisher sends Home Assistant [MQTT discovery](https://www.home-assistant.io/integrations/mqtt/#mqtt-discovery) configs and states for each device, from the [REST API](rest-api.md) and its event stream (`mqtt.py`, `mqtt_publisher.py`, `bridge_device.py`). Every message is retained, at QoS 1 (`Message.retain`, `mqtt.py` `_publish`). For how to turn it on, see [Home Assistant (MQTT)](../guide/home-assistant.md).

## Topics

`<prefix>` is `modbus_bridge` unless `--mqtt-prefix` (or `--prefix`) says otherwise. `<serial>` is the device's SunSpec serial (model 1 `SN`) as a slug: lower case, anything but letters and digits as `_` (`slug`). A device without a serial is not published: it could not keep a stable identity. `<point>` is the point's key as a slug, `m` first when it starts with a digit: `713.SoC` is `m713_soc`.

| Topic | Payload |
|---|---|
| `homeassistant/sensor/<prefix>_<serial>_<point>/config` | The point's discovery config (JSON) |
| `<prefix>/<serial>/<point>/state` | The value as text |
| `<prefix>/<serial>/<point>/available` | `online`, or `offline` while the device does not give the point |
| `<prefix>/<serial>/availability` | `online`; `offline` when the publisher stops, and the broker's last will |
| `homeassistant/sensor/<prefix>_<serial>_last_command/config`, `..._last_command_result/config` | The two Last Command configs, with `--settings` only |
| `<prefix>/<serial>/last_command` | The Last Command (JSON) |
| `homeassistant/binary_sensor/<prefix>_bridge/problem/config`, `homeassistant/sensor/<prefix>_bridge/heartbeat/config` | The bridge's own device: one per bridge (per prefix) |
| `<prefix>/bridge/problem` | Any device refused, not ready or failing (JSON) |
| `<prefix>/bridge/heartbeat` | The time, every 60 s (`HEARTBEAT_SECONDS`) |

The publisher subscribes to `homeassistant/status`: when Home Assistant sends `online` (it has started), every config and state is sent again.

## A point

A point's entity needs both the device's and the point's availability (`availability_mode: all`). From the bridge on the emulator, `713.SoC`:

```text
homeassistant/sensor/modbus_bridge_<serial>_m713_soc/config
```

```json
{"unique_id": "modbus_bridge_<serial>_m713_soc", "name": "State of Charge",
 "state_topic": "modbus_bridge/<serial>/m713_soc/state",
 "availability": [{"topic": "modbus_bridge/<serial>/availability"},
                  {"topic": "modbus_bridge/<serial>/m713_soc/available"}],
 "availability_mode": "all",
 "device": {"identifiers": ["modbus_bridge_<serial>"], "name": "FranklinWH aGate X <last 8 of SERIAL>",
            "manufacturer": "FranklinWH", "model": "aGate X", "serial_number": "<SERIAL>",
            "sw_version": "V12R02B60D00"},
 "origin": {"name": "Modbus Connection Bridge", "sw_version": "0.1.0",
            "support_url": "https://github.com/david2069/modbus-bridge"},
 "enabled_by_default": true, "unit_of_measurement": "%", "suggested_display_precision": 1,
 "device_class": "battery", "state_class": "measurement"}
```

```text
modbus_bridge/<serial>/m713_soc/state       33.0
modbus_bridge/<serial>/m713_soc/available   online
```

Entities of SunSpec models 101–103, 111–113, 124, 160, 201–204, 211–214, 502, 701, 713 and 714, and of points whose key starts with `label.` (`ENABLED_BY_DEFAULT_MODELS`, `enabled_by_default`; the code's comment calls them inverters, meters, storage, batteries and DERs), are enabled by default; other models' (settings, curves) are created disabled. The web page's **Home Assistant** tab ([The web page](../guide/web-page.md)) and `GET /api/v1/devices/{id}/ha-entities` show what is sent for each point, built by this same code.

## Last Command

With `--settings`, after a write through the API (`commands.py`, after Direct Connect's `command_feedback.py`):

```json
{"command": "704.WMaxLimPct → 70", "time": "2026-12-10T10:00:00.123+11:00", "source": "api",
 "message": "Confirmed: 704.WMaxLimPct → 70", "result": "confirmed", "detail": "",
 "result_time": "2026-12-10T10:00:01.456+11:00", "slug": "704.WMaxLimPct", "asked": 70}
```

`result` is `sent`, `accepted`, `confirmed`, `refused` or `failed`. **Last Command** shows `command` (attributes `time`, `source`); **Last Command Result** shows `message` (attributes `result`, `detail`, and `time` from `result_time`). Neither has an availability topic, so the last command stays readable while the device is down.

## The bridge's own device

```json
{"problem": false, "open": 0, "devices": [{"device": "unit1", "state": "live", "why": null}]}
```

`state` is `live`, `paused`, `refused`, `not ready` or `failing`; the last three count as a problem (`bridge_device.py` `device_state`). At most 20 devices are listed. The problem sensor is `ON` while `problem` is true.

## Clean-up

After each snapshot the publisher reads the retained configs under `homeassistant/sensor/+/config` and deletes this device's that the snapshot no longer has (from a change made while it was not running), with their state and availability topics: an empty retained message on each (`stale`, `remove_stale`). A config is this device's only if its device identifiers are. A `removed` event deletes that point's entity the same way.
