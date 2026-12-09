# Test plan: a dashboard, copied from Modbus Bridge

Status: written on 2026-12-05, before the change; run the same day. All passed.

## 1. Purpose

The owner opened the web page on a real aGate and found nothing like the siblings (owner, 2026-12-05: "all very underwhelming. Nothing like FranklinWH DC or Modbus Bridge"; "AGAIN YOU HAVE A MODEL"). The page was a register table only. The model is Modbus Bridge's dashboard. This step copies its layout and cards, filled with the values this bridge already reads.

**Baseline:** franklinwh-modbus-bridge 83fbeed:
- `templates/tabs/dashboard.html`;
- `static/css/design-system.css`;
- `docs/images/ui/dashboard-full.png`.

User-visible only. MIT, the same owner; credited in THIRD_PARTY_NOTICES.md.

| Modbus Bridge | modbus-bridge, this step | Source of each value |
|---|---|---|
| Sidebar: Dashboard, System view, SunSpec Explorer, Logs, Sequencer, Schedule, Home Assistant, Energy Costs, Settings, Guide (corrected 2026-12-09 from MB 83fbeed `partials/sidebar.html`); brand, version, links at the foot | Sidebar: **Dashboard**, **Explorer** (the current points table, MB's name for it), Quirks, Audit log, Settings | — |
| Top bar: GRID · SOLAR · LOAD · battery state dots, "Connected", the time | The same | `label.grid_connection_status`, `label.solar_total_power`, `label.home_load_power`, `label.battery_inverter_state`; the device's state |
| Device bar: Viewing, Model, Serial, IP, Unit, SoC (corrected 2026-12-09: SoC, not FW, at MB 83fbeed `dashboard_tab.js:1522`); Grid and Inverter pills | The same | Model 1, the device's address; `label.grid_connection_status`, `701.InvSt` |
| Power Flow Summary: Solar, Home, Battery, Grid, each with Generating/Consuming/Discharging/Importing… | The same, the same words and colours | `label.solar_total_power`, `label.home_load_power`, `label.battery_power_fine` (> 0 discharging), `701.W` (> 0 importing; the family's grid power: franklinwh-modbus `tools/franklinwh_control_standalone.py:522`) |
| AC Power: Voltage, Frequency, Apparent, Current, Power Factor, Reactive | The same | `701.LNV`, `701.Hz`, `701.VA`, `701.A`, `701.PF`, `701.Var` |
| Battery State of Charge: ring; Active reserve, SoH, Mode | The same | `713.SoC`, `label.battery_reserve_active`, `713.SoH`, `label.battery_operating_mode` |
| Solar AC Inputs: Total, Proximal, Remote 1, Remote 2 | The same rows; "Local" for Proximal, our label's word | `label.solar_total_power`, `…_local_power`, `…_remote_power_1`, `…_remote_power_2` |
| Battery: DC Power, SoC, Available, Max Charge, Ambient, Status, SoH, Rated, Max Discharge, Cabinet | The same | `714.DCW`, `713.SoC`, `713.WHAvail`, `702.WChaRteMaxRtg`, `701.TmpAmb`, `713.Sta`, `713.SoH`, `713.WHRtg`, `702.WDisChaRteMaxRtg`, `701.TmpCab` |
| Lifetime Energy: Solar PV Total, Discharged, Charged, Grid Export, Grid Import | The same | `label.solar_energy_total`, `714.DCWhInj`, `714.DCWhAbs`, `701.TotWhInj`, `701.TotWhAbs` |
| Live Points: tiles | The same eight tiles | as above |
| Solar Forecast, Energy Flow, Battery Control, Operating Mode controls, Power History, Events History | **Not in this step.** The bridge has no history store, forecast or controls yet. Those cards are left out, not shown empty. | — |

1. **Rule 8: a missing value shows "—" and says why on hover.** It is never 0. A row whose point the device does not have is left out. A card with no rows is left out.
2. **Every value shows its source key on hover,** as Modbus Bridge's "show sources" does.
3. **The cards are data.** A list in the page gives each card's rows as point keys, so another SunSpec device fills the cards it can.
4. **The dashboard opens first.** The current table becomes the **Explorer** tab, unchanged inside.
5. **The page gets Modbus Bridge's look:**
   - its colours: cyan accent, slate, amber solar, orange draw, emerald export;
   - dark and light, following the system;
   - its cards and labels.
6. **One small server change:** the device summary gains `where` (`host`, `port`, `unit`), for the device bar's IP and Unit, as Modbus Bridge shows. The values come from `/api/v1/devices/{id}/points`.

## 2. Setup

1. The project `.venv`.
2. The emulator on 127.0.0.1:5131; the bridge on 8128; headless Chrome for screenshots. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`; a new test checks every key in the page's card list is either a SunSpec point or a label the FranklinWH quirk set defines, so no card points at nothing | All pass | Any fails |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | Open the page against the emulator, desktop width; screenshot | The dashboard opens first; the cards as in the table, each with a value from the emulator; the top bar and device bar filled | A card missing or empty, or 0 where the API has no value |
| T4 | Compare each shown value with the API's `/points` for the same moment | All match, with the right sign words (Discharging when the battery power > 0) | Any differs |
| T5 | A point with no value (the emulator's `label` with no value, or a stopped emulator) | "—", the reason on hover; the stale note when the device fails | 0 or blank |
| T6 | Phone width (390 px) and dark mode; screenshots | Cards stack in one column; readable in both themes; no sideways scroll | Overlap or sideways scroll |
| T7 | Explorer, Quirks, Audit log and Settings tabs | As before | Any broken |
| T8 | Rule 4 | No real address, serial, name or email in the change or the screenshots kept | Any |
| T9 | Stop everything | Ports 5131, 8128 and 9333 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. **History, charts, the solar forecast, energy flow, controls and events.** Modbus Bridge has them; this bridge has no store or controls for them yet. They are separate steps.
2. The owner's real aGate. The owner looks after the push.
3. Re-ordering and hiding cards (Modbus Bridge's "Cards" menu).

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15; emulator 0.3.3 on 5131; bridge on 8128; headless Chrome.

**Found while running, and changed:**
1. The device bar printed "null" when there was no error (`replaceChildren` turns `null` into text); fixed.
2. Enum names: "Ok" is now "OK", as Modbus Bridge shows short names.
3. The Lifetime Energy labels were not coloured; fixed.
4. On a phone, the sidebar left a gap above the top bar; fixed.
5. With no state of charge, the ring drew a dot; it is now empty.
6. An existing test forbids any outside link in the page, so the sidebar foot has no GitHub or Docs links (Modbus Bridge has them); it links the bridge's own `/docs`.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `681 passed` (3 new in `tests/test_dashboard.py`: all 31 card keys are SunSpec points or FranklinWH labels; "—" for no value; the dashboard opens first) |
| T2 | Pass | `All checks passed!`, 127 files already formatted |
| T3 | Pass | Dashboard first; cards: Power Flow Summary, AC Power, Battery State of Charge, Solar AC Inputs, Battery, Lifetime Energy, Live Points. Top bar "GRID · SOLAR · LOAD · DISCHARGING", "Connected"; device bar with maker, model, serial, IP, unit, FW, Grid "On Grid", Inverter "Running". No script errors. |
| T4 | Pass | All 39 shown values match `/points` (for example 241.8 V, 49.99 Hz, 33 %, 94.1 %, 13.6 kWh, 6.34 MWh discharged; "Discharging" with the battery at +720 W). Home and battery differed from a later API read only by one poll. |
| T5 | Pass | Emulator stopped: "Failing" in the top bar, the reason in the device bar, every value "—", no 0 anywhere. |
| T6 | Pass | 1280 px light and dark, 390 px: no sideways scroll; cards in one column on the phone. |
| T7 | Pass | Explorer, Quirks, Audit log and Settings open as before. |
| T8 | Pass | The change has no IP, serial or email; the guide's screenshot shows the emulator (127.0.0.1, its MOCK serial). |
| T9 | Pass | Ports 5131, 8128 and 9333 free; no traceback. The owner's 5120 and 8080 untouched. |

**Corrected after the push (2026-12-05):** Grid Export and Grid Import showed "—", on the wrong belief that no bridge reads a grid energy counter. Modbus Bridge reads `701.TotWhInj` and `701.TotWhAbs` (`docs/energy-totals-sensors-design.md:37-38`), and this bridge reads them too. They now show those values. Checked against `/points`: 4.93 MWh exported and 1.51 MWh imported from the emulator. The grid power sign, > 0 importing, is Modbus Bridge's documented convention (`docs/user/ui/dashboard.md:92`).

**Also corrected (2026-12-05):** the device bar showed FW where Modbus Bridge shows SoC (its #258: firmware moved to Info). It now shows SoC (`713.SoC`), and firmware stays in the Explorer. The guide's screenshot was taken again: SoC 34 % in the device bar, Grid Export 4.61 MWh, Grid Import 1.46 MWh. Test ports 5131 and 8128 stopped afterwards.

**Not done:** the guide's older Explorer and Quirks screenshots still show the old page header; their content is unchanged.
