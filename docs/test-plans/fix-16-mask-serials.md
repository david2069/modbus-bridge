# Test plan: #16, the log export masks every form of a serial

Status: written on 2026-12-07, before the code. Results in section 5.

## 1. Purpose

Issue #16: **Logs → Export** promises "serials and IP addresses masked", but `mask()` replaces only the exact, case-sensitive serial and its last 8 characters. Two forms pass unmasked:

1. **The slug form.** MQTT lines name topics and unique ids made with `slug(serial)`: lower case, other characters as `_`, and an `m` in front when it starts with a digit. `FWH-ABCD1234EF` appears as `fwh_abcd1234ef`.
2. **A refused device's serial.** "Device X refused: another device answers at this address: it reports <maker> <model> <serial>" names a serial that is not in the known list.

A user who attaches the export to a public issue leaks the serial (rule 4).

After the fix:

1. Masking ignores case.
2. For each known serial, its slug form and the slug's last 8 characters are masked too.
3. The serial reported by a device that was refused at an address is added to the known list (`DeviceService.refused_serial`).
4. IP addresses and loopback behave as before.

Masking more than needed (an unrelated string that happens to match) is acceptable; masking less is not.

Baseline: FranklinWH Modbus Bridge's `support/log_export.py` masks the known serials and IPv4 addresses; whether it masks slug forms was not checked. This fix covers the forms this bridge itself writes.

## 2. Setup

The project `.venv`; unit tests on `logbuffer`, and the API test client with the mock unit (as `tests/test_logs.py`). No device, emulator or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `mask()` with serial `FWH-AB12-CD34` (dashes, so the slug `fwh_ab12_cd34` differs in more than case) on "…under modbus_bridge/fwh_ab12_cd34" and "unique id fwh_ab12_cd34_713_soc" | No `ab12` or `cd34` (any case) left; `<SERIAL>` in its place | Any of it left |
| T2 | `mask()` on `fwh-ab12-cd34` and `FwH-Ab12-cD34` | Both masked | Either left |
| T3 | A serial starting with a digit, `1005-0012-AB`, in "m1005_0012_ab_713_soc" | Masked | Left |
| T4 | API export after the device is refused for another device reporting `SN-OTHER-9999`, with that line in the log | `SN-OTHER-9999` not in the export | Present |
| T5 | Existing `test_mask_serials_hosts_and_ips_but_not_loopback` and export tests | Pass | Fail |
| T6 | Mutation checks: (a) make `mask()` case-sensitive again → T2 fails; (b) leave the refused serial out of the known list → T4 fails; (c) drop the slug forms → T1 and T3 fail | They fail | They pass |
| T7 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. Serials in other free text a device sends (for example a model string containing the serial in another form).
2. The unmasked `GET /api/v1/logs` view (local and token-protected; only the export is meant for sharing).
3. Host names other than the configured device host.

## 5. Results

Run on 2026-12-07. All passed.

| # | Result |
|---|---|
| T1–T3 | Pass. Before the fix all three failed (the slug and lower-case forms were left). The first version used serials without separators (`FWH-ABCD1234EF`, `10050012AB`); there the case-insensitive match alone already caught the slug, so dropping the slug forms still passed (mutation c survived). The serials now have dashes, and mutation c fails. |
| T4 | Pass. Before the fix the refused serial was in the export. A recheck test also asserts that a refusal sets `refused_serial`. |
| T5 | Pass. |
| T6 | Pass: (a) case-sensitive → 1 failed; (b) refused serial left out → 1 failed; (c) no slug forms → 2 failed. |
| T7 | Pass: 730 passed; ruff clean; 151 files formatted; `mkdocs build --strict` clean. |
