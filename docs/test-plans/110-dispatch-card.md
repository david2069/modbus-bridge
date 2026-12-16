# Test plan: a read-only Battery Dispatch card (#110)

Approved by the owner on 2026-12-14: "yes" to the read-only Dispatch card, and "Yes, add them" to the new Home Assistant entities. On 2026-12-16, after a review of both sibling bridges, "yes" to three changes: Direct Connect's words, a command line for either path, and missing registers treated as franklinwh-modbus `dispatch_source()` treats them.

## What changes

| | Before | After |
|---|---|---|
| Reads on an aGate | nothing in 17000–17099 | 17022–17027 (DispEna, DispMod, DispW, DispTmOut, DispSoC), one read of 6 registers per poll. Read only: nothing is written |
| API points | — | `raw.disp_ena`, `raw.disp_mod`, `raw.disp_w`, `raw.disp_timeout`, `raw.disp_soc`; `label.battery_dispatch` |
| Home Assistant | — | 5 raw entities (disabled by default, as every raw reading) and "Battery dispatch" (enabled) |
| Dashboard | — | a **Battery Dispatch** card after Battery: Dispatch; "Modbus extensions" (the command) and "Time limit (as set)" only while 17022 = 1; "Modbus SunSpec" (the command) only while WSetEna = 1; aGate status |

`label.battery_dispatch` (rule `fwh-n12-dispatch`), as franklinwh-modbus `dispatch_source()` decides it, with 15016 for "source unknown". "Not read" means no value (a failed read, or 0xFFFF on 17022):

| 17022 DispEna | M704 WSetEna | 15016 | Value | Shown as |
|---|---|---|---|---|
| 1 | 1 | any | `force_both` | Force (Modbus SunSpec and Modbus extensions) |
| 1 | 0 or not read | any | `force_extensions` | Force (Modbus extensions) |
| 0 or not read | 1 | any | `force_sunspec` | Force (Modbus SunSpec) |
| 0 | 0 | 6 | `source_unknown` | Dispatch active (source unknown) |
| 0 | 0 | read, not 6 | `none` | None |
| not read, with the other 0; or both 0 and 15016 not read | | | `unknown` | Not known (a register could not be read) |

The command lines, in Direct Connect's form (its `source_text`, `remoteForceText`): extensions "Force Charge 2000 W, target 99%" from 17023, 17024 and 17027; SunSpec "Force Discharge 2000 W" from WSet when WSetMod is 1, else "Force Discharge 40% of maximum power" from WSetPct; > 0 is discharging. A part with no value shows "—".

No "VPP": nothing measured supports it (the Direct Connect session's runs, #105).

## Sources

1. Register meanings: franklinwh-modbus `src/franklinwh_modbus/registers/franklinwh_17000.json`, commit 1e518ab (MIT), used as data. Not documented by FranklinWH; tested there on V12R02B60D00 and V12R02B65D00, one site.
2. A 17000 dispatch leaves M704 WSet at 0, and 15016 reads 6 during it: the Direct Connect session's runs on 2026-12-14, one site, V12R02B65D00, relayed on #105. Not measured by this repo.
3. The classification: franklinwh-modbus `controller.py` `dispatch_source()`, commit b162afa, restated as data; "source unknown" and no "VPP" as agreed with the Direct Connect session. The words: franklinwh-direct-connect-bridge commit 739fe95. Neither is a dependency.

## Setup

1. Unit tests: `tests/test_franklinwh_set.py`, with made-up values.
2. Page tests: `tests/test_ui_dispatch.py`, the app in this process (made-up device from `tests/test_api.py`) with the card's points added to `/points` through Playwright routes (as `tests/test_ui_grid.py`). No network, no device.
3. End to end, on this Mac only: the emulator on 127.0.0.1:5502 (it serves 17000–17099 on V12 profiles), then the bridge. A dispatch is set in the emulator by writing 17022–17027 **while the bridge is stopped** (rule 7), then the bridge is started. No real device.
4. Release gates: `tools/browser_pass.py`'s Customise check lists the cards, so its card list gains "dispatch". The number of checks does not change.

## Steps and pass/fail

1. Rule: every row of the table above, including 17022 = 1 with 15016 not 6; a path that is on is named when the other was not read; "unknown", never "none", when a path that is off or 15016 was not read.
2. Readings: the addresses are 17022, 17023, 17024, 17025 (2 registers) and 17027; 0xFFFF gives no value on DispEna and DispMod; DispSoC 990 reads 99.0; DispTmOut 0xFFFFFFFF reads as such; each names its source.
3. Card while a 17000 dispatch is on: "Force (Modbus extensions)" in amber, "Force Charge 2000 W, target 99%", the time limit; the card right after Battery.
4. Card at rest, with 17023–17027 and M704 still holding a command: only Dispatch ("None", green) and aGate status.
5. Each source named, with a command line for each path that is on; "VPP" never shown.
6. The SunSpec command: watts both ways, and a share of the maximum both ways.
7. "Not known" in grey; DispTmOut 0xFFFFFFFF reads "No limit"; a part of the command with no value is "—"; no value for the result is "—" and no command line.
8. A device without the FranklinWH rule (M704 only): no card.
9. End to end, at rest: the API has the six new points, `label.battery_dispatch` reads `none`, and the card shows None.
10. End to end, a charge dispatch set in the emulator: `force_extensions`, and the card shows its command.
11. End to end, the emulator's V10 profile (no 17000–17099): the new raw points have no value, and the card shows what the rule gives from M704 and 15016.
12. Full suite, ruff, mkdocs `--strict`; G1s against the emulator.
13. Mutation check: break each part and see a test fail, each run with a time limit.

## Not covered

1. A real aGate (rule 6). A V10 aGate is tried on the emulator's V10 profile only.
2. What the aGate follows when both 17022 and WSetEna are set: shown as both, not guessed.
3. A real VPP dispatch: never seen, so never named.
4. Home Assistant in the VM (G1): the new entities are published by the existing code path; G1 runs in the next release's gate.
5. Notifications, writes through 17000, and keeping the values in history: not in this item.

## Results

1. Unit and page tests: `tests/test_franklinwh_set.py` 61 passed; `tests/test_ui_nav.py` with `tests/test_ui_dispatch.py` 23 passed. `tests/test_dashboard.py` now also checks the card's `raw.` keys against the set's readings.
2. Mutation check, each alone, each run limited to 180 s, the file restored after (an earlier run without a limit hung and was stopped; its results were not used):

   | Broken | Failed |
   |---|---|
   | a command shown while its path is off | 17000 dispatch shows its command |
   | the card drawn without the rule | not drawn without the FranklinWH rule |
   | the old words ("Force (SunSpec)") | each source is named |
   | None shown in amber | at rest |
   | the SunSpec sign reversed | the SunSpec command |
   | WSetPct ignored | the SunSpec command |
   | a missing part shown as 0 | a part with no value is a dash |
   | "No limit" not named | no time limit |
   | "both" when only one flag is set | 5 in `test_franklinwh_set.py` |
   | "source unknown" called none | N12 values |
   | a register not read called none | a register not read |
   | 0xFFFF on DispEna read as a value | readings decode |
   | a card key renamed (`raw.disp_soc`, `raw.disp_mod`, `raw.disp_w`) | every dashboard key exists |

   "SunSpec checked before extensions" changed nothing: with "both" checked first the order of the other two cannot matter, so it was replaced by "both when only one flag is set".
3. End to end on 2026-12-16, emulator only:
   - V12 profile at rest: 459 points (453 before), `label.battery_dispatch` `none`; the card shows None and aGate status, at 1440 px and 390 px, no sideways scroll, no console errors.
   - The bridge stopped, 17022–17027 written in the emulator as [1, 1, 2000, 0, 600, 990], the bridge started again: `force_extensions`, 15016 read 6, and the card shows "Force (Modbus extensions)", "Force Charge 2000 W, target 99%" and "600 s". Looked at by eye: two columns wrapped the command line on desktop, so the card now uses one column, as Solar AC Inputs.
   - V10 profile (no 17000–17099): the five readings have no value (Modbus exception 2), logged once each; `label.battery_dispatch` reads `unknown` and the card shows "Not known (a register could not be read)". Each poll still tries the six reads (one block, then each alone), as for any refused reading.
4. Full suite 872 passed; ruff clean; mkdocs `--strict` built.
5. G1s on 5b9dba2 against the emulator: **50/50**.
6. G1 on 5b9dba2 (the VM: HAOS 18.4, Core 2026.12.0, Supervisor 2026.12.2, aarch64), fresh install, the emulator as the device, the add-on pinned to the commit by hand (#106): **58/58**. The Customise check inside Home Assistant listed the new card. Home Assistant then had "Battery dispatch" (enabled) and the five raw sensors (disabled by integration), nothing else new.
7. Not covered: a real aGate, a SunSpec dispatch end to end (the emulator's M704 was not driven; page tests cover the wording), and a real VPP dispatch.
