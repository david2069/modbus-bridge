# Test plan: #12, a write whose read-back fails

Status: written on 2026-12-06, before the code. Results in section 5.

## 1. Purpose

Issue #12: when a write succeeds but the read-back after it fails, the API answers 502 "nothing was written: the device gave an error before the write", and the control log says `failed`. The register does hold the new value. The report is wrong about a device write.

After the fix:

1. The write is reported as made: HTTP 200, `ok` true, `confirmed` false, `after` null (missing, never guessed; rule 8).
2. `detail` says the value was written and could not be read back, with the error, so whether it changed is not known.
3. The control log has `write` then `result` (not `failed`), with `confirmed` false and that detail.
4. Errors before the write (the read of the value before) still give 502 "nothing was written"; errors from the write itself keep their message.

Baseline: Direct Connect and Modbus Bridge answer `{ok, confirmed, detail}`, with `confirmed` false when the read-back does not match; neither words a read-back failure as "not written". We follow the same shape.

## 2. Setup

The project `.venv`; the library's mock unit (`MockModbusConnection`), as `tests/test_writes_q6a.py`. No device, emulator or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | New test: write `704.WMaxLimPct` = 70; the mock fails every request after the write (`ModbusTimeoutError`) | 200, `ok` true, `confirmed` false, `after` null, `detail` says "written 70" and "could not be read back"; register holds 70; log actions `write`, `result` | 502, "nothing was written", or log `failed` |
| T2 | New test: the read before the write fails | 502 "nothing was written"; nothing written; log `refused` | Anything else |
| T3 | Mutation check: undo the fix, run T1 | T1 fails | T1 passes |
| T4 | Full suite, `ruff check .`, `ruff format --check .`, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real device or emulator: the read-back failure is injected in the mock; the timing of a real timeout is not tested.
2. The web page's wording of the reply (it shows `detail` as given).

## 5. Results

Run on 2026-12-06. All passed.

| # | Result |
|---|---|
| T1 | Pass. Before the fix it failed as #12 says: 502 "nothing was written: the device gave an error before the write: ModbusTimeoutError". The first version of the test wrapped only `write_registers`; the model write uses `write_register`, so no failure was injected and it reported "confirmed". The test now wraps both. |
| T2 | Pass (before and after the fix): 502 "nothing was written", register 50, log `refused`. |
| T3 | Pass: with `writes.py` restored to main, T1 fails (1 failed, 31 passed). |
| T4 | Pass: 722 passed; ruff clean; 148 files formatted; `mkdocs build --strict` clean. |
