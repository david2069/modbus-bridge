# Test plan: #14 and #15, the check after a reconnect and unexpected poll errors

Status: written on 2026-12-06, before the code. Results in section 5.

## 1. Purpose

1. **#14:** after a reconnect, the bridge checks the device again (design Q3). When the model chain has changed, it swaps in the new device and quirks and clears "check due" **before** it reads which of the new chain's points are implemented. If that read fails (one timeout after a firmware update and reboot), the poller is never moved to the new chain, and later checks compare against the already-swapped device and log "unchanged". The bridge keeps reading the old chain until restart.
2. **#15:** a poll that raises anything other than a Modbus error (for example a rule that overflows, or the #14 path) is only logged by the poll loop. Nothing marks the points unavailable, so the last values stay published as current, against rule 8.

After the fix:

1. **#14:** everything the check needs from the device (discovery, and the new chain's implemented points when the chain changed) is read before anything is changed. If any of it fails, nothing is swapped, the points are unavailable with "not checked after a reconnect: …", and the check stays due. The next good check moves the poller to the new chain.
2. **#15:** any unexpected error in a poll marks every point unavailable with "poll failed unexpectedly: <error>", and the device's `last_error` says so. The traceback is logged once at ERROR until a poll succeeds again, then at DEBUG, so a failing rule does not flood the log. The next good poll restores the values.

Baseline: not checked. Both sibling pollers catch broad exceptions so the loop keeps running (franklinwh-modbus-bridge `modbus/poller.py`, franklinwh-direct-connect-bridge `poller.py`), but whether they then mark every value unavailable was not traced. This fix follows rule 8 here.

## 2. Setup

The project `.venv`; the library's mock unit, as `tests/test_recheck.py`. No device, emulator or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Chain changes (Model 713 removed) and the link is lost; the read of the new chain's implemented points fails once; poll | Poll does not raise; points unavailable with "not checked after a reconnect"; the device still has the old chain; a check is still due | Raises, swaps the device, or clears the check |
| T2 | Same, then the device answers; poll | The poller reads the new chain; `713.SoC` removed; device chain `[1]` | The old chain stays |
| T3 | The poller raises `ValueError` during a poll | `poll_once` does not raise; every point unavailable; `last_error` names the error; one ERROR line with traceback | Old values remain, or it raises |
| T4 | T3 twice more, then a good poll | No more ERROR lines (DEBUG only); after the good poll the values are back and `last_error` is clear | A traceback per poll, or values not back |
| T5 | Existing `tests/test_recheck.py` | All pass | Any fails |
| T6 | Mutation checks: (a) restore `_recheck_device` to main, run T1–T2; (b) remove the catch in `poll_once`, run T3–T4 | They fail | They pass |
| T7 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real firmware update on a device or an emulator: the chain change and the failure are injected on the mock.
2. Why a rule overflows (#33 covers formula limits); here only that the points go unavailable.

## 5. Results

Run on 2026-12-06. All passed.

| # | Result |
|---|---|
| T1 | Pass. Before the fix the poll raised `ModbusTimeoutError` out of `poll_once`. After: no raise; `713.SoC` unavailable; "not checked after a reconnect"; device chain still `[1, 713]`; check still due. |
| T2 | Pass: chain `[1]`, `713.SoC` removed, check cleared. |
| T3 | Pass. Before the fix `ValueError: boom` escaped `poll_once`. After: all points unavailable, `last_error` "poll failed unexpectedly: ValueError: boom", one ERROR line with traceback. |
| T4 | Pass: one ERROR line over three failed polls; the good poll restores 87.5 and clears `last_error`. |
| T5 | Pass: the 7 existing recheck tests. |
| T6 | Pass. (a) With the new chain read after the swap, as on main: T1 fails (the error now surfaces as "poll failed unexpectedly", not as a check failure). (b) With the catch narrowed to `ArithmeticError`: T3–T4 fail. |
| T7 | Pass: 727 passed; ruff clean; 150 files formatted; `mkdocs build --strict` clean. |
