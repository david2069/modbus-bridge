# Test plan: #13, the user-quirk test read obeys pause, "refused" and "not checked"

Status: written on 2026-12-06, before the code. Results in section 5.

## 1. Purpose

Issue #13: checking or saving a user reading (`POST …/user-quirks/check`, `PUT …/user-quirks/reading/{id}`) makes a test read under the poll lock but without the guards `read_registers` has. While the Modbus client is paused to free the device's one client slot, the test read reopens the link (the library connects on demand) and leaves it open (rule 7). It also reads from a device marked "another device answers at this address", or one not checked since the link was lost.

After the fix:

1. The test read refuses, with HTTP 503 and the same words as `GET …/registers`, while the device is paused, refused, or not checked since the link was lost. Nothing is read, and a paused link stays closed.
2. Both endpoints use one guard shared with `read_registers`, so the two cannot drift apart.
3. A device that is not in any of those states is test-read as before.

Baseline: in both sibling bridges a paused or stopped Modbus client makes no reads from any path (Modbus Bridge #568: Diagnose holds the lock and honours Stop). We match.

## 2. Setup

The project `.venv`; the library's mock unit, as `tests/test_user_quirks.py`. No device, emulator or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Pause (state set, link dropped); `POST …/user-quirks/check` with a reading; then `PUT …/user-quirks/reading/{id}` | Both 503 "paused"; no new read events; the unit stays disconnected; nothing saved | Any read, a reconnect, or another status |
| T2 | Mark the device refused; check a reading | 503 "refused"; no read | A read |
| T3 | Mark the device "not checked since the link was lost"; check a reading | 503 "not been checked"; no read | A read |
| T4 | Existing `test_reading_gets_a_test_read` | Still passes (test read 7) | Fails |
| T5 | Mutation check: undo the guard in `check_user_item`, run T1–T3 | They fail | They pass |
| T6 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real device or emulator, or a second client being refused by one: the read is counted on the mock.
2. The other unguarded-status problems of the user-quirk endpoints (#32).

## 5. Results

Run on 2026-12-06. All passed.

| # | Result |
|---|---|
| T1 | Pass. Before the fix: 200 with `test_read` 7 while paused (the read reopened the link). After: 503 "paused" from both endpoints, no read events, unit disconnected, nothing saved. |
| T2 | Pass: 503 "refused", no read. |
| T3 | Pass: 503 "has not been checked since the link was lost", no read. |
| T4 | Pass. |
| T5 | Pass: with the guard line removed from `check_user_item`, T1–T3 fail (3 failed, 17 passed). |
| T6 | Pass: 723 passed; ruff clean; 148 files formatted; `mkdocs build --strict` clean. |
