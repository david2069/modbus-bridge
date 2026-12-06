# Test plan: MQTT status in Settings

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

The owner (2026-12-05): "Where is Admin - MQTT, HA ?"; (2026-12-06) "WHEN ARE WE GETTING LOGS!! OR MQTT OR MQTT HA ENTITIES MAPPING / VIEW". This step adds Modbus Bridge's MQTT status (Settings, "MQTT Broker"; `api/mqtt_api.py` status at 22a050b), read only. Editing the broker needs a settings store and comes later; lessons from Modbus Bridge's issues (#90, #544, #103: the page must show only what the client really uses) say to show the settings in use, not a form.

| # | Shown | From |
|---|---|---|
| 1 | Off, with how to turn it on, when the bridge runs without `--mqtt` | `serve` |
| 2 | Broker (host, port, login or not, TLS, where the settings came from), topic prefix, discovery prefix. Never the password | `Broker.describe()`, as the start-up log |
| 3 | Per device: state (starting, waiting for the device, connecting, connected, broker lost), topics, connected since, messages sent, last publish, reconnects, last error with its time | The publisher in this process (`mqtt.STATUS`) |
| 4 | API `GET /api/v1/mqtt` (token when Security is on) | |

A publisher run on its own (`modbus-bridge mqtt`) is not shown: it is another process. The page says so.

## 2. Setup

amqtt 0.12.1 in a scratch venv on 127.0.0.1:18833 (anonymous); the emulator on 5136; the bridge on 8133 with the FranklinWH set and `--mqtt --mqtt-host 127.0.0.1 --mqtt-port 18833`; headless Chrome via Playwright 1.47. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | pytest, ruff | All pass | Any |
| T2 | `GET /api/v1/mqtt` after 10 s | enabled, broker text, connected, messages > 0, no password | Otherwise |
| T3 | Stop the broker 8 s | broker lost, reconnects counted, last error shown | Still "connected" |
| T4 | Start it again | connected again, messages go on rising | Stuck |
| T5 | Settings in the page; Logs → Integrations; 390 px | The MQTT section as in 1–3; the MQTT lines under Integrations; no sideways scroll | Missing, scroll or a script error |
| T6 | Stop everything | 5136, 8133, 18833 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. Editing the broker in the page, Test connection, Republish and Unpublish (need a settings store; MB #103, #131, and a real MQTT CONNECT for the test, not a TCP one).
2. The HA entities view: the next step.

## 5. Results

Run on 2026-12-06.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `711 passed` (3 new: off without `--mqtt`, the in-process publisher's state with no password in the answer, the page's section); ruff clean |
| T2 | Pass | `127.0.0.1:18833, without login, no TLS, from options`; unit1 connected; 1388 messages; base `modbus_bridge/<serial>` |
| T3 | Pass | `broker lost`, reconnects 2, `[Errno 61] Connection refused` |
| T4 | Pass | connected, 2846 messages and rising |
| T5 | Pass | The section shows broker, prefixes, and unit1 connected, 2866 messages, last publish 2 s ago, 2 reconnects, the last error with its time; Integrations lists the `mqtt` lines (start, warnings while the broker was down, reconnect); 390 px: `scrollWidth` 390; no page errors |
| T6 | Pass | 5136, 8133, 18833 free; the owner's 5120 and 8080 untouched |
