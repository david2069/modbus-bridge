# Test plan: Q5b, a device that cannot be reached at start

Status: written on 2026-12-04, before the code; run the same day, all passed. Results are in section 5.

## 1. Purpose

Q5 left a gap ("Not covered" 1 in `q5-several-devices.md`): one device that cannot be reached at start stops the whole bridge, so the others are not served either. Now:

1. **At start,** a device whose connection or set-up fails because it cannot be read is logged with its id and address. It is left "not ready", and the bridge serves the other devices.
2. **Retry:** each such device is set up again every 30 s in the background, for as long as the bridge runs. There is no limit: a device that comes back an hour later is served. The first failure is logged at WARNING, the repeats at DEBUG, and success at INFO.
   - "Cannot be read" means a Modbus error (no connection, timeout, an exception reply), no SunSpec found, or a network error.
   - Any other error at start still stops the bridge, as today (exit code 3), because it is a set-up mistake, not a device that is down. The same error in a later retry stops retrying that device, with an ERROR log and the reason in the API.
3. **API:** a device that is not ready shows `"ready": false` and `"last_error"` with why. Its points are empty and its other pages answer 503, as today.
4. **Serials:** devices found at start with one serial still stop the bridge, as in Q5. A device that comes up later with a serial another device already has is refused on its own. It is never polled, the log gives an ERROR naming both devices, the API's `refused` field says why, and the others carry on.
5. **MQTT:** the publisher of a device that is not ready waits, logs it once, and asks again every 5 s. It does not stop the bridge, and it starts publishing once the device is ready. A device that was never ready has no Home Assistant device yet. If it had one from an earlier run, HA shows it `offline`, which is the last thing that run sent. Nothing stale is shown as live.
6. **One device:** the same applies. With one unreachable device the bridge now keeps running and retries, instead of exiting. The API and health check answer, and the device shows not ready. This is a change, the same as the siblings.
7. `INSTALL.md` updated.

**Baseline (sibling bridges, checked on 2026-12-04 at franklinwh-direct-connect-bridge 69cc898 and franklinwh-modbus-bridge 00aaa08):**

| | Direct Connect | Modbus Bridge | modbus-bridge (Q5b) |
|---|---|---|---|
| A gateway down at start | its poller loop keeps running and retries; the others are not affected | `_bring_up_gateways` is "isolated" so one gateway "can't abort the whole startup"; the gateway's `health` is `unreachable` with `last_error` | the device is not ready, with `last_error`; the others are served; set-up retried every 30 s |
| Retry limit | none (the poll loop) | the MQTT wiring is retried every 5 s for 10 minutes, then an ERROR | none; a limit would stop quietly and leave the device unserved |
| A serial already owned by another gateway | that gateway only is stopped, logged and notified (`identity_error`) | that gateway only (`serial_refused`) | at start: the bridge stops (Q5); later: that device only is refused (`refused`) |
| MQTT for a gateway not up yet | not published until it is | "publishing INACTIVE until it is", retrying | the publisher waits and retries every 5 s |
| Names copied | — | `last_error`, "unreachable" in the log | `last_error` |

## 2. Setup

1. The project `.venv`.
2. Live: emulators on 127.0.0.1:5122 (profile `agate-v12r02b60d00-candidate`) and 127.0.0.1:5123 (profile `agate-v12r02b65d00-candidate`, `--serial MOCK00000000B6500002` unless a step says otherwise), both `--no-control`. The bridge API is on 127.0.0.1:8120, with `amqtt` 0.12.2 and a login on 127.0.0.1:1885, as in Q5. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) one of two devices fails set-up with a Modbus error at start; the other is served; the failing one is `ready: false` with `last_error`, and the log names it; (2) it succeeds on a later try, is ready and polls; (3) the first failure is logged at WARNING and the repeats at DEBUG; (4) a device that comes up later with a serial already taken is refused, and the other keeps polling; (5) any other error at start still stops the bridge with exit code 3; (6) the publisher waits for a device that is not ready, does not stop the bridge, and publishes once it is ready; (7) stopping while a retry waits ends cleanly. To check the tests can fail, take the retry out. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | The bridge with `--devices` for both emulators and `--mqtt`; only 5122 started | The bridge runs. agate-b60 is served, with points and an HA device `online`. agate-b65 shows `ready: false` with `last_error`; the log names it once at WARNING. Health answers. | The bridge stops, or agate-b60 is not served |
| T4 | Start the 5123 emulator | Within 40 s agate-b65 is ready, has points, and has its own HA device `online`; agate-b60 is not affected | Not within 40 s, or agate-b60 affected |
| T5 | As T3, then start 5123 with the same serial as 5122 | agate-b65 is refused with an ERROR naming both devices; `refused` is set; it has no HA device; agate-b60 is not affected; the bridge keeps running | The bridge stops, agate-b65 is polled or published, or agate-b60 is affected |
| T6 | One device (`--device-host 127.0.0.1 --device-port 5123`, no `--devices`) with 5123 down; then start it | The bridge runs, health answers and the device is not ready; once the emulator runs, the device is served | The bridge exits, or the device is not served |
| T7 | SIGTERM while agate-b65 is still being retried | Stops within 10 s; agate-b60 `offline`; no traceback | Any not met |
| T8 | Stop everything | Ports 5122, 5123, 8120 and 1885 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. Docker: the same code and options; not run again.
2. Two units behind one gateway where only one answers: tested with fakes only.
3. A device that is set up but never answers again stays polled and unavailable, as before; that is not this step.

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15; broker amqtt 0.12.2 with a login on 1885; emulators on 5122 (`agate-v12r02b60d00-candidate`) and 5123 (`agate-v12r02b65d00-candidate`); API on 8120.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `591 passed` (8 new in `tests/test_device_down_q5b.py`; the MQTT test device given `"ready": true`). Checked they can fail: with the retry taken out, 3 failed; put back. |
| T2 | Pass | `All checks passed!`, 104 files already formatted |
| T3 | Pass | The bridge ran, and health answered 200. agate-b60 was ready with 451 of 453 points and `online` on the broker. agate-b65: `"ready": false`, `last_error` "ModbusConnectionError: could not connect to 127.0.0.1:5123". The log has one WARNING: "Device agate-b65 (127.0.0.1:5123 unit 1) cannot be read: …". The publisher logged once: "Device agate-b65 is not ready (…); publishing it once it is". |
| T4 | Pass | Emulator started at 13:36:23; "Device agate-b65 (127.0.0.1:5123 unit 1) set up after 3 tries" at 13:36:42; the publisher logged "Device agate-b65 is ready" and published it. Both have 451 of 453 points and both are `online`. 906 configs, one set of 453 per device (amqtt sends each retained message twice; counted by topic). agate-b60 kept its values. |
| T5 | Pass | With the same serial: "ERROR … Device agate-b65 (127.0.0.1:5123 unit 1) refused: it reports the same serial MOCK0000FC9FB6494384 as device agate-b60 (127.0.0.1:5122 unit 1); Home Assistant would merge them into one device. It is not read until the bridge is restarted". `refused` was set, 0 of 453 points available, and no configs were sent for it (453 on the broker, all agate-b60). Its availability from the T4 run stayed `offline`. agate-b60 was not affected, and the bridge kept running. |
| T6 | Pass | One device on 5123, down: the bridge kept running, health 200, `"ready": false` with `last_error`. Emulator started: "set up after 2 tries"; ready, 420 implemented points. |
| T7 | Pass | SIGTERM with agate-b65 still being retried: stopped in 0.2 s; both availabilities `offline`; no traceback. |
| T8 | Pass | Configs cleared; emulators, broker and bridge stopped; ports 5122, 5123, 8120 and 1885 free; no traceback in any log. The owner's 5120 and 8080 untouched. |

**Changed after T6:** the start-up warning said "serving the others" even with one device; it now says "the bridge carries on and tries it again every 30 s".

`INSTALL.md`: "A device that is down at start" in section 4; "does not do" item 2 updated.
