# Test plan: P2 step 24, volt-var curve voltages read as volts on V12R02B65D00

Status: written on 2026-12-04, before the code; run the same day, all passed (T3 with one plan wording fix). Results are in section 5.

## 1. Purpose

The reference aGate was updated to firmware V12R02B65D00 on 2026-12-03. Without a quirk set for that firmware, its volt-var curve voltages (`705.Crv[n].Pt[n].V`) show as 207–258 `VNomPct` instead of volts, in the API, the web page and HA. The step 23 sets match only V10R01B04D00 and V12R02B60D00 (design 2b, S2).

Evidence: a read-only read of the reference aGate on V12R02B65D00, 2026-12-03, posted on david2069/franklinwh-modbus issue #146 (comment 7375210265). Model 705 is unchanged from V12R02B60D00: `V_SF` −2, `NPt` 4, curves 1–3 with `Pt` V 20700/22000/24000/25800 and Var 4400/0/0/−6000. `VRef` was not present in the model as read; the quirk does not touch `VRef`.

1. A third firmware-layer set, `quirk_sets/franklinwh-v12r02b65d00.json`, matched on the FranklinWH maker names and V12R02B65D00 only (min = max), with quirk `fwh-fw12b65-q-705-v`: point `705.Crv[*].Pt[*].V`, units `V`, with its reason and source. A range from B60 to B65 is not used, because it would also cover B61–B64, which nobody has read (S2).
2. Only the unit changes; the value is kept. Model 705 stays disabled by default in HA.

## 2. Setup

1. The project `.venv`.
2. The emulator (franklinwh-gateway-emulator in `~/dev/franklinwh-gateway-emulator`) on 127.0.0.1:5122 with `--no-control`, profile `agate-v12r02b60d00-candidate`, and the API on 127.0.0.1:8120 with `--quirks src/modbus_bridge/quirk_sets` and the PICS profile SM-000028. Ports 5120 and 8080 are the owner's run and are left alone.
3. The emulator has no V12R02B65D00 profile and no option to set the firmware, so B65 itself is covered by the unit tests only (section 4).

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. `tests/test_volt_var_volts.py` gains V12R02B65D00: the file loads as firmware layer with sources; on B65 the 12 `V` points are in `V` with quirk `fwh-fw12b65-q-705-v` only, for both maker names; `VRef`, `VRefAuto` and `Var` keep their units; V12R02B61D00, V12R02B64D00 and V12R02B65D01 keep `VNomPct`; switched off by id, `VNomPct`. To check the tests can fail: change the B65 match to V12R02B66D00. | All pass; the changed match fails | Any fails, or the change passes |
| T2 | `ruff check .` and `ruff format --check .` | No problems | Any problem |
| T3 | Emulator profile `agate-v12r02b60d00-candidate`: `GET …/points` and `…/quirks` | The 12 points in `V` with quirk `fwh-fw12-q-705-v` only; the B65 set is listed and not applied | Any not met |
| T4 | Stop the emulator and API; check ports 5122 and 8120 | Both free | Any in use |

## 4. Not covered

1. **A device on V12R02B65D00 through the bridge end to end:** the emulator cannot report that firmware. The match itself is covered by T1. An emulator profile for B65 is asked for in the emulator repo.
2. Firmware between or after the ones read (B61–B64, B66 and later): they keep `VNomPct`, which is wrong if they also use volts; the "not verified" mark of S5 is not built yet.
3. A real aGate.

## 5. Results

Run on 2026-12-04, emulator from `~/dev/franklinwh-gateway-emulator`, `--no-control`.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `510 passed` (16 in `tests/test_volt_var_volts.py`). Checked they can fail: the B65 match moved to V12R02B66D00 gave 2 failures; put back. |
| T2 | Pass | `All checks passed!`, 92 files already formatted |
| T3 | Pass | Profile `agate-v12r02b60d00-candidate`: all 12 `705.Crv[1..3].Pt[1..4].V` in `V`, values 207, 220, 240, 258, quirk `fwh-fw12-q-705-v` only. The log shows sets `franklinwh` and `franklinwh-v12r02b60d00` applied, with no load error. **Plan wording fixed:** `/quirks` lists only the sets that apply, so the B65 set is not listed there rather than "listed and not applied". |
| T4 | Pass | My emulator and API stopped; ports 5122 and 8120 free. The owner's run on 5120 and 8080 was not touched. |

Asked for an emulator profile for V12R02B65D00: david2069/franklinwh-gateway-emulator#409.
