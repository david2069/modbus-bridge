# Test plan: #51 part A, the write audit in a database, with what was sent and the reply

Status: written on 2026-12-09, before the code. Results in section 5.

## 1. Purpose

The control log (`writes.py` `ControlLog`, `control-<id>.jsonl`) records each write as a point and a scaled value. It does not record the register, the raw values sent or the device's reply, and it grows forever. #51, approved by the owner on 2026-12-09, targets parity with the siblings, taking the newer version where both have the function.

Baseline:

| | FranklinWH Modbus Bridge c7059a3 (`store/modbus_audit.py`, 2026-10-21) | Direct Connect c6a577c (`db.py:1848`, 2026-12-05) | This step |
|---|---|---|---|
| Store | SQLite | SQLite | SQLite (stdlib `sqlite3`), `modbus-bridge.db` in the `--settings` folder |
| Per write | time (ms), PDU address, raw register values, the reply (`ok` or the error), initiator | time, gateway, source, action, detail, result, ok | time (ms), device, who, source, action, point, **PDU address and raw values as sent**, **the reply** (`ok`, or the error and Modbus exception code), before, asked, after |
| Retention | 90 days and 200,000 rows | newest 2,000 rows | 90 days and 200,000 rows (MB's, the larger) |
| If logging fails | the write is still sent | the action is still taken | **nothing is sent** (kept from today; exceeds both) |
| What is captured | SunSpec writes only; the library's raw 155xx writes are missed | — | every Modbus write the bridge sends for a command, recorded at the point where it is sent |

After this step:

1. Each Modbus write request is recorded at the moment it is sent: one `write` row with the PDU address and the raw values, logged and on disk **before** the request goes out. If the row cannot be saved, the request is not sent.
2. The outcome row (`result`, `failed`) carries the reply: `ok`, or the error with its Modbus exception code when the device sent one.
3. Refusals, Allow writes changes and pause, resume and restart are recorded as today, in the same table.
4. `source` says where the action came from. Today every action comes through the REST API (the web page sends no write commands: `ui/index.html` has no `/command` call, and its pause and Allow writes buttons use the same API), so it is `api`; MQTT and schedules will add theirs. `who` is unchanged (the token, or the trusted network).
5. Rows older than 90 days, and rows beyond the newest 200,000, are removed when a row is added.
6. An existing `control-<id>.jsonl` is imported once, on first use, and the file is left as it is.
7. `GET /api/v1/devices/<id>/control-log` and Logs → Writes show the same entries as before, with the new fields.

## 2. Setup

The project `.venv`; modbus-connection's mock unit, as `tests/test_writes_q6a.py`. A temporary settings folder per test. No device, emulator or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Write `704.WMaxLimPct` = 70 | `write` row with the PDU address of WMaxLimPct and raw `[700]` at scale -1 (or `[70]` at 0), before 50, asked 70; then `result` with reply `ok`, after 70; `source` `api` | Address or values missing or wrong; reply missing |
| T2 | The same with a write quirk that moves the base | The `write` row has the moved address, the one actually sent | The polled address |
| T3 | The device answers the write with exception 3 | `failed` row with the reply naming the error and `exception_code` 3 | No code, or a `result` row |
| T4 | The database cannot be written (the db path is a folder) | 500 "not written"; nothing reached the device | The register changed |
| T5 | Refusals, Allow writes, pause/resume/restart | Same actions, fields and order as today's tests | Any missing |
| T6 | Every row from the API | `source` `api` | Missing |
| T7 | Retention: rows at 91 days and over the row cap | Removed when a row is added; newer kept | Kept, or newer removed |
| T8 | An existing `control-unit1.jsonl` with two lines | Imported once (not again on a second open), file unchanged, shown first | Lost, doubled, or the file changed |
| T9 | Mutation checks: (a) log after the send instead of before; (b) drop the reply; (c) skip retention | T4, T3, T7 fail | They pass |
| T10 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real device: the mock only (rule 6).
2. The CSV and JSON export with a date range: #51 part B.
3. Home Assistant's Last Command and Last Command Result: #51 part C.
4. Writes from MQTT or a schedule: this bridge has neither yet; `source` has room for them.
5. Concurrent bridges sharing one settings folder: not supported today either.

## 5. Results

Run on 2026-12-09. All passed.

| # | Result |
|---|---|
| T1 | Pass: `write` row with address 40085 (`704.WMaxLimPct`), raw `[700]` at scale -1, before 5.0, asked 70, source `api`, no reply yet; `result` with reply `ok`, after 70; time in UTC to the millisecond. |
| T2 | Pass: with the base-0 write quirk the row has address 85, the one sent. |
| T3 | Pass: exception 3 gives a `failed` row with `exception_code` 3 and the error in `reply`. |
| T4 | Pass: with the database path a folder, 500 "not written" and no request reached the mock. |
| T5 | Pass: the existing write, pause and Security tests, now reading the database. |
| T6 | Pass: `source` `api` on every row. Found and fixed during the run: a request whose `slug` was a list could not be saved, so its refusal went unlogged; such a slug is now stored as its JSON text. |
| T7 | Pass: a row at 91 days is removed and one at 89 days kept; with the cap at 3, the newest 3 are kept. Note: rows imported from an old file that are older than 90 days are removed at the next row, as any other row. |
| T8 | Pass: two old lines imported once (not again after a "restart"), first in order, the file unchanged; another device's rows kept apart. |
| T9 | Pass. (a) Logging after the send: T3 and T4 fail. (b) No reply: T1, T2 and T3 fail. (c) No age retention: T7 fails. |
| T10 | Pass: 750 passed; ruff clean; 159 files formatted; `mkdocs build --strict` clean. |
| Extra | On the emulator (0.3.3, 127.0.0.1:5502, stopped afterwards), over Modbus TCP: `704.WMaxLimPct` = 70 written and confirmed; the row has address 311 (base 0, quirk `fwh-w-base0`), raw `[700]`, then reply `ok`. |
