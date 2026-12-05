# Test plan: the bridge's own Home Assistant device (heartbeat, problem)

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

The gap analysis (Summary 4) flagged a serious gap: a bridge that hangs keeps its last values retained in Home Assistant, which then shows stale data as live. Modbus Bridge (`publish/bridge_device.py`, 22a050b, its #324) and Direct Connect (its #286) close it with a device for the bridge itself. This step copies that.

| # | Entity | Detail |
|---|---|---|
| 1 | Bridge heartbeat | sensor, timestamp, diagnostic; `<prefix>/bridge/heartbeat`, retained ISO 8601 UTC, every 60 s, **only after `GET /api/v1/devices` answers**, so a hung API shows an old time |
| 2 | Bridge problem | binary_sensor, problem, diagnostic; `<prefix>/bridge/problem`, retained `{problem, open, devices[]}`; on while a device is refused, not ready or failing; paused is not a problem. The same states as the page's device bar |
| 3 | Both | No availability topic (readable while things are down); one device per prefix, identifiers `<prefix>_bridge`; its own broker connection; re-sent when HA starts; ends with the device publishers |
| 4 | Options | On with `run --mqtt` and `modbus-bridge mqtt`; `--no-bridge-device` on the separate publisher |

## 2. Setup

amqtt 0.12.1 (scratch venv) on 127.0.0.1:18833; the emulator on 5137; the bridge on 8134 with the FranklinWH set and `--mqtt`. The owner's 5120 and 8080 left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | pytest, ruff | All pass; the suite no faster or slower than before | Any |
| T2 | Read the retained bridge topics | Both configs; a heartbeat; problem off, unit1 live | Missing |
| T3 | Stop the emulator; read after the next heartbeat | Problem on, unit1 failing with the reason | Off |
| T4 | Kill the bridge with SIGKILL; read 70 s later | The heartbeat still shows the old time | A newer time, or the topic cleared |
| T5 | Stop everything | 5137, 8134, 18833 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. The HA automation in the guide was not run in a real Home Assistant.
2. A hang inside the poller with the API still answering: the heartbeat goes on; Bridge problem shows "failing" only when the poller reports an error.

## 5. Results

| # | Result | Output |
|---|---|---|
| T1 | Pass | `719 passed` in 6.9 s (5 new: the configs, the problem by device state, UTC time, a heartbeat only when the API answers, none on a 503). The first run took 21 s: three tests that stub the device publishers made the real bridge loop dial 192.0.2.20; they now stub it too, and the bridge task is cancelled when the device publishers end |
| T2 | Pass | Both configs (diagnostic, problem and timestamp); heartbeat `22:49:13+00:00`; `{"problem": false, "open": 0, "devices": [{"device": "unit1", "state": "live", "why": null}]}` |
| T3 | Pass | Emulator stopped at 22:49:32; at 22:50:13: `"problem": true, "open": 1`, unit1 `failing`, "could not connect to 127.0.0.1:5137" |
| T4 | Pass | Killed at 22:51:03; at 22:52:16 the heartbeat still read `22:50:13` |
| T5 | Pass | 5137, 8134, 18833 free; the owner's 5120 and 8080 untouched |
