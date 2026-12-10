# Developers Guide

For people writing code, automations or dashboards that talk to the bridge: over its REST API, its event stream, or MQTT and Home Assistant. To use the bridge's own web page, read [The web page](../guide/web-page.md) instead. To change the bridge itself, read [Contributing](contributing.md).

!!! warning "Writes reach real devices"
    A write goes to the device the bridge polls. Develop against the emulator (`franklinwh-gateway-emulator`, [Try it without a device](https://github.com/david2069/modbus-bridge/blob/main/INSTALL.md#try-it-without-a-device)), never a live device. Writes are off until you allow them ([Writes](../guide/writes.md)).

## How the pieces fit

| Piece | What it does | Code (`src/modbus_bridge/`) |
|---|---|---|
| Poller | One Modbus client per device: finds the SunSpec models, reads the points, applies the quirks | `poller.py`, `sunspec.py`, `quirks.py` |
| REST API | `/api/v1/...` over the poller's results; writes, pause and settings | `api.py`, `service.py` |
| Event stream | `/api/v1/devices/{id}/events`: a snapshot, then each change | `api.py` `event_stream` |
| Web page | `/ui`: one HTML file that reads everything from the REST API | `ui/index.html` |
| MQTT publisher | A client of the REST API and the event stream; sends Home Assistant discovery and states. In the bridge (`run --mqtt`) or on its own (`modbus-bridge mqtt`) | `mqtt.py`, `mqtt_publisher.py`, `bridge_device.py` |

The web page and the MQTT publisher use the same public API as your own code: nothing they show comes from elsewhere.

## Pages in this guide

| Page | What it covers |
|---|---|
| [REST API](rest-api.md) | Sign-in, errors, the event stream, OpenAPI |
| [REST endpoint reference](api-endpoints.md) | Every operation, generated from the bridge's own schema by `tools/gen_api_reference.py` |
| [How the web page uses the API](web-ui.md) | What the page fetches on each tab, and how often |
| [MQTT and Home Assistant](mqtt.md) | Topics, discovery configs, availability, retained messages, with sample payloads |
| [Contributing](contributing.md) | Setting up, the checks every change passes, and the repository's rules |

## How this guide was checked

Each statement was read from the code named next to it, on `main` at commit `34e65d3` (version 0.1.0 plus the add-on, 2026-12-10). The sample payloads were made by the bridge's own code: the points from the bridge running against the emulator (franklinwh-gateway-emulator, local build 0.3.4.d), passed through the publisher's `DiscoveryPublisher`. The values are the emulator's; serials are replaced with `<SERIAL>`, and their slug with `<serial>`. Nothing here was checked against a real device or a real Home Assistant.
