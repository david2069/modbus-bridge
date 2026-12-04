# Test plan: Q7a, pause, resume and restart the Modbus client

Status: written on 2026-12-04, before the code; run the same day. All passed, after one change found in T7 (section 5).

## 1. Purpose

Issue #1, first step. An aGate's Modbus TCP server takes one client. Before a live test, every other client must let go of port 502 without stopping the bridge. So:

1. **States:** on; paused until a time; paused until resumed. A pause has a reason and who made it. "Until resumed" must be asked for explicitly (`"until": null`).
2. **A pause covers a connection.** Pausing a device pauses every device at the same host and port (units behind one gateway), and the answer names them. The connection is closed (`disconnect`), and nothing is read or written:
   - polls, set-up retries (Q5b), register reads and writes all stop;
   - the points show as unavailable, with "paused until … (reason)" (rule 8);
   - the API shows `"paused": {…}` in the device summary, and the web page shows the state "paused";
   - health stays OK.
3. **Resume:**
   - It happens at the time by itself, within one poll interval, or at once on request.
   - The device is then checked again before it is trusted, as after a reconnect: the same serial, and its firmware and chain.
   - A device that was not set up yet is set up.
4. **Restart:** the connection is closed and the device is checked again at once. For a device that is not ready, its set-up is tried at once. A restart is refused (409) while paused. Unlike Modbus Bridge, where a restart resumes a stopped gateway, a pause made to free the aGate for a test must not end by accident.
5. **Survives a restart of the bridge:** the pause is saved in `--settings DIR`. A bridge started during a pause does not connect to that device until the time. A pause that ended while the bridge was stopped is logged as ended.
6. **Needs `--settings`,** as writes do, because every action is logged and the state is saved. Without it, the actions answer 403.
7. **Log:** each pause, resume (by request or at the time) and restart is a line in the control log, with the token, reason and time. The bridge log has a WARNING for each.
8. **API:**
   - Per device: `GET /api/v1/devices/{id}/modbus-client` gives `{state, until, reason, by, since, devices}`.
   - `POST …/modbus-client/pause` takes `{"minutes": 30, "reason": "…"}` or `{"until": "2026-12-04T21:00:00+11:00" | null, "reason": "…"}`. Minutes run from 1 to 10080 (a week); a time must be in the future and give its time zone.
   - `POST …/modbus-client/resume` and `POST …/modbus-client/restart`.
   - The same under `/api/v1/modbus-client` act on every device; the GET lists each.
9. **Web page:** the Settings tab gets a "Modbus client" part. It shows the state and has: Pause for 15 min, 30 min or 1 h; Pause until a time; Resume now; Restart. Each has the optional reason.
10. `INSTALL.md` updated.

**Baseline (sibling bridges, checked on 2026-12-04 at franklinwh-direct-connect-bridge #1024, a design not yet built, and franklinwh-modbus-bridge 1b42b4c; user-visible behaviour only):**

| | Direct Connect (#1024) | Modbus Bridge | modbus-bridge (Q7a) |
|---|---|---|---|
| States | On / Paused until HH:MM (reason) / Off | Started / Stopped (no end time) | On / paused until a time / paused until resumed (asked for explicitly) |
| Scope | the bridge | one gateway | one connection (its devices), or every device |
| API | `GET /api/modbus/client`, `POST …/pause {minutes\|until, reason}`, `…/resume`, `…/restart` | `POST /api/gateways/{id}/start`, `/stop`, `/restart` | #1024's shape under `/api/v1/devices/{id}/modbus-client` and `/api/v1/modbus-client` |
| Survives a restart | yes | yes (Stop) | yes, in `--settings` |
| Restart while paused | not said | resumes the gateway | refused (409): a pause must not end by accident |
| Log | Audit trail | admin action and an HA notice | control log and the bridge log |

## 2. Setup

1. The project `.venv`.
2. Live: two emulators, on 127.0.0.1:5125 (`agate-v12r02b60d00-candidate`) and 5126 (`agate-v12r02b65d00-candidate`, `--serial MOCK00000000B6500002`), both `--no-control`. The bridge with `--devices` for both, `--settings`, and `--mqtt` to the `amqtt` broker with a login on 1885, as in Q5. API on 8122. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) a pause closes the connection, and no read or write reaches the device while paused; (2) devices at the same address pause together; others do not; (3) the points are unavailable with the reason, and the summary shows `paused`; (4) it resumes at the time and is checked again; (5) resume on request; (6) restart checks again, and is refused while paused; (7) the pause is saved and is still in force after a bridge restart; one that ended while stopped is logged; (8) bad bodies are refused (no minutes or until, both, 0 minutes, a past time, a time without a zone); (9) without `--settings`, 403; (10) a not-ready device is not retried while paused; (11) every action is in the control log; (12) the bridge-wide paths act on every device. To check the tests can fail: let a poll run while paused. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | Pause agate-b65 for 1 minute | Within 1 s the bridge has no connection to 5126 (`lsof`); agate-b65's points are unavailable with "paused until …"; agate-b60 is unaffected; HA shows agate-b65's entities unavailable | A connection stays, or agate-b60 is affected |
| T4 | Wait for the time | Within one poll interval after the time it reconnects, is checked, and its points have values; "resumed" in both logs | Not resumed |
| T5 | Pause the whole bridge (`/api/v1/modbus-client/pause`, until null), restart the bridge process, then `/api/v1/modbus-client/resume` | No connection to 5125 or 5126 from start to resume; both devices `"paused"` after the restart; both served again after resume | Any connection while paused, or not served after |
| T6 | Restart agate-b60; then pause it and try a restart | Restart: reconnects and is checked, values back; while paused: 409 | Not checked, or a restart while paused goes through |
| T7 | The web page in a browser, Settings tab | The state and the buttons are shown; "Pause for 15 min" pauses (state shown), "Resume now" resumes | Not shown, or no effect |
| T8 | Stop everything | Ports 5125, 5126, 8122 and 1885 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. Home Assistant controls (Q7b) and scheduled windows (Q7c).
2. A real aGate; the emulator only.
3. Writes queued during a pause: they are refused, not kept for later.

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15; emulator `franklinwh-gateway-emulator` (commit 79f737a) on 5125 (`agate-v12r02b60d00-candidate`) and 5126 (`agate-v12r02b65d00-candidate`); broker amqtt 0.12.2 with a login on 1885; API on 8122, polling every 5 s; headless Chrome for T7.

**Found in T7, and changed:** the pause buttons took their reason from the "Allow writes" reason box, so a reason typed for one could be logged for the other. The Modbus client part now has its own reason box. T7 was run again.

**Also changed while writing the tests:** resume and restart without `--settings` answered 200 when nothing was paused; now every action answers 403 without it, as planned. A restart of the whole bridge while any device is paused is refused (409) before any device is restarted, so it is never half done.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `645 passed` (24 new in `tests/test_pause_q7a.py`). Checked they can fail: with the pause check in the poll removed, 2 failed; put back. |
| T2 | Pass | `All checks passed!`, 109 files already formatted |
| T3 | Pass | Paused agate-b65 for 1 min, reason "T3". Within 1 s the bridge had no connection to 5126; the one to 5125 stayed. agate-b65: 0 of 453 points available, `last_error` "paused until 2026-12-04T09:27:05+00:00 (T3)", `paused` in the summary. In the broker, all 453 of its entities `offline`; agate-b60 kept 451 `online`. |
| T4 | Pass | Resumed 3 s after the time ("resumed by bridge: the pause ended at its time"), "checked after a reconnect: unchanged", 451 of 453 points back, entities `online`. Both lines in the control log. |
| T5 | Pass | Whole-bridge pause until resumed: both `paused`, no connection. Bridge process restarted: "is paused until resumed (T5 roll call), set by token 1 at …" and "not connected until then" for each; no connection to 5125 or 5126 for 20 s; `ready: false` with the reason. After the whole-bridge resume, both "set up" and served, 451 of 453 points each, both `online`. |
| T6 | Pass | Restart of agate-b60: a new connection (new local port), "checked after a reconnect: unchanged", values back. Paused for 10 min, then restart: 409 "is paused until … (T6); resume it first"; still paused. Each action in the control log. |
| T7 | Pass, after the change above | Settings tab: "Modbus client: on" and the buttons. "Pause for 15 min" with the reason "T7 from the page": the state showed "paused until … (T7 from the page), by token 1", and the device list showed agate-b60 `paused`. "Resume now": back to "on". No error on the page; both in the control log with the reason. |
| T8 | Pass | Broker configs cleared; emulators, broker, bridge and Chrome stopped; ports 5125, 5126, 8122, 1885 and 9333 free; no traceback in any log. The owner's 5120 and 8080 untouched. |

`INSTALL.md`: new section 8b; "What it does" and "does not do" updated.
