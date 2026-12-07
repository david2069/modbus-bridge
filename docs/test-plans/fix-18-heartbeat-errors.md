# Test plan: #18, the bridge heartbeat keeps going after a bad API answer

Status: written on 2026-12-07, before the code. Results in section 5.

## 1. Purpose

Issue #18: the bridge's own Home Assistant device sends a heartbeat after each good answer from the bridge's API (`GET /api/v1/devices`). The loop catches only `httpx.HTTPError` (the fetch) and `aiomqtt.MqttError` (the broker). Any other error ends the task for good while the bridge keeps running:

1. `response.json()` on a 200 that is not JSON (for example a proxy's HTML error page, or an empty body at start-up) raises `ValueError`;
2. a JSON body that is not the list of devices (for example an object) breaks `bridge_device.messages`.

Home Assistant then sees the heartbeat age and reports the bridge stopped, although it runs, until the bridge is restarted.

After the fix:

1. Any error from fetching or reading the API answer skips that heartbeat (no heartbeat is the signal HA watches), logs a warning with the error, and the loop carries on.
2. A broker error still ends the MQTT session and reconnects, as before.
3. When the API answers properly again, heartbeats resume without a restart.

Baseline: FranklinWH Modbus Bridge's bridge device (`publish/bridge_device.py`, 22a050b) is the model; whether its loop survives a non-JSON answer was not checked.

## 2. Setup

The project `.venv`; the fake MQTT client and `httpx.MockTransport`, as `tests/test_bridge_device.py`. No broker, device or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | The API answers 200 with HTML for the first calls, then the device list | The task is still running at the end; no heartbeat while the answer is HTML; heartbeats after; one warning naming the error | The task ends, or no heartbeat after recovery |
| T2 | The API answers 200 with a JSON object (not a list), then the list | As T1 | As T1 |
| T3 | Existing bridge device tests (heartbeat only after the API answers; none on 503) | Pass | Fail |
| T4 | Mutation check: narrow the catch back to `httpx.HTTPError`, run T1–T2 | They fail | They pass |
| T5 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real broker and Home Assistant: the heartbeat's age as HA sees it is not measured.
2. The separate `mqtt` publisher's per-device streams (#22 covers their status).

## 5. Results

Run on 2026-12-07. All passed.

| # | Result |
|---|---|
| T1 | Pass. Before the fix the task ended at the first HTML answer. After: still running; heartbeats only for good answers (at most calls − 2); a "Bridge heartbeat not sent: API answer: JSONDecodeError …" warning. |
| T2 | Pass. Before the fix the task ended. After: still running; heartbeats resume. |
| T3 | Pass. |
| T4 | Pass: with the catch narrowed to `ArithmeticError`, T1 and T2 fail (2 failed, 5 passed). |
| T5 | Pass: 732 passed; ruff clean; 152 files formatted; `mkdocs build --strict` clean. The bridge device tests are timing-based (0.05 s beats over 0.4 s); 10 runs in a row all passed. |
