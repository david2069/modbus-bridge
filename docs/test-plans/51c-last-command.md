# Test plan: #51 part C, Home Assistant's Last Command and Last Command Result

Status: written on 2026-12-09, after the code and before its tests (rule 3 asks for the plan before any test). Results in section 5.

## 1. Purpose

#51 item 5. Baseline:

| | franklinwh-direct-connect-bridge 0a1ccaa `command_feedback.py`, c6ca447 `publish/entities.py` (2026-12-05/07) | franklinwh-modbus-bridge 88f000e `publish/entities.py` (2026-10-26) | This step |
|---|---|---|---|
| Entities | **Last Command** (`command`; attributes time, source) and **Last Command Result** (`message`; attributes result, detail, time), on the aGate device | Last Command Result only | DC's two, the newer: same names, value keys, attributes and icons |
| Topic | one JSON topic, `last_command`, retained | — | `<prefix>/<device>/last_command`, retained |
| `result` | sent, accepted, confirmed, refused, failed | — | the same |
| After a restart | seeded from the Audit trail | — | seeded from the control log |
| Commands | mode, reserve, off-grid, circuits, restart; setup changes are not commands | — | writes; Allow writes and pause/resume/restart of the Modbus client are not commands |

Our wording: the command is `<point> → <value>` (`704.WMaxLimPct → 70`), and the result is `<Result>: <point> → <value>`. DC writes "Operating mode → Self-Consumption" and "Confirmed: Self-Consumption"; our commands are SunSpec points, which have no such names.

Availability: none, as the bridge's own device, so the last command stays readable while the device is down. DC's availability for these two: not checked.

The two sensors are sent only for a device with a control log (`--settings`): without one, no write is possible, so they would never have a value. The stale-entity clean-up keeps them while they are sent, and removes them otherwise.

## 2. Setup

The project `.venv`; the mock unit (`tests/test_writes_q6a.py`); the publisher's fake MQTT client and SSE transport (`tests/test_device_event.py`). No broker, device or emulator.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `fold` over write → result (confirmed / not confirmed), failed, refused, and a pause row | sent → confirmed / accepted with the write's time kept and `result_time` the result's; failed and refused with the error as `detail`; pause leaves it unchanged; states at most 64 characters | Any other |
| T2 | A write through the API, then the snapshot and a subscriber | `last_command` confirmed; subscriber gets `sent` then `confirmed`; the SSE stream sends `event: command` | Missing or out of order |
| T3 | A new service on the same settings folder (a restart) | `last_command` is the last write's, from the log | None |
| T4 | Configs and state | Two configs with DC's names, templates and icons, the device's identifiers and no availability; one retained JSON state | Any differ |
| T5 | `stale()` with and without `commands` | Kept with; removed without | Removed while sent, or kept without |
| T6 | `follow()`: snapshot with `commands` and a payload, then a `command` event; and a snapshot without `commands` | Configs and state sent, then the new state; nothing without | Missing, or sent without a control log |
| T7 | HA view (`ha-entities`) with and without `--settings` | Two extra rows with the state; none without | Rows missing or always shown |
| T8 | Mutation checks: (a) `stale()` ignores `commands`; (b) a result row always "accepted" | T5, T1 fail | They pass |
| T9 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real Home Assistant: the configs are checked as JSON, not as entities HA shows.
2. Commands from Home Assistant: this bridge takes none yet, so there is no "Sent" before a HA write and no duplicate-tap refusal, as DC has.
3. DC's availability for the two entities: not checked.

## 5. Results

Run on 2026-12-09. All passed.

| # | Result |
|---|---|
| T1 | Pass. |
| T2 | Pass: `sent` then `confirmed`; `event: command` on the stream. Found and fixed during the run: on the first command after a start, the log was read for the seed only after the command's `write` row was saved, so the `sent` event was never sent. The seed is now read before the command's first row. |
| T3 | Pass; without `--settings`, `commands` is false and there is no Last Command. |
| T4 | Pass. |
| T5 | Pass. |
| T6 | Pass: configs and state sent, still retained after the stale clean-up, then the new state; nothing without a control log. |
| T7 | Pass. |
| T8 | Pass. (a) `stale()` ignoring `commands`: T5 and T6 fail. (b) Always "accepted": 4 tests fail. (c) Without the early seed: T2 fails. |
| T9 | Pass: 763 passed; ruff clean; formatted; `mkdocs build --strict` clean. |

Not checked live: no broker on this Mac (Docker answered 500), so the entities were not seen in Home Assistant or on a broker. The install smoke test runs without `--settings`, so it does not send them either.
