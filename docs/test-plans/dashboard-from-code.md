# Test plan: the dashboard, matched to Modbus Bridge's code

Status: written on 2026-12-05, before the change; run the same day. All passed.

## 1. Purpose

The first dashboard (`dashboard.md`) was copied from Modbus Bridge's docs and screenshots, not its code (owner, 2026-12-05: "you should build from code not god dam screenshots"). Reading the code found 13 differences. This step makes the page do what the code does.

**Baseline:** franklinwh-modbus-bridge 83fbeed:
- `templates/tabs/dashboard.html`, `templates/partials/topbar.html`;
- `static/js/app.js` (`fmt`, `powerColour`, `socColour`, the store's getters);
- `modbus/reserves.py`.

It reads through franklinwh-modbus 20f117e, `controller.py` (`grid_mode` from DERMode, `battery_state`, `ac_type`). MIT, the same owner; already credited in THIRD_PARTY_NOTICES.md §6.

| # | Modbus Bridge's code | This step |
|---|---|---|
| 1 | Battery power is `714.DCW` (`POINT_SOURCES.battery_power_w`) | Power Flow, the Live tile and the top bar use `714.DCW` |
| 2 | Grid mode from `701.DERMode` bits: bit 2 PV Clipped, bit 1 Grid Forming, bit 0 Grid Following (`controller.py:1024-1033`) | The Grid pill and the Grid Status tile use `701.DERMode` the same way. **Differs:** when DERMode has no bit set, Modbus Bridge shows "Grid Following (default)"; that's a guess, so we show "—" (rule 8). The aGate's PICS marks DERMode not implemented; the bridge shows it once the device gives a value. Without it, the pill and tile are left out, as for any point the device lacks. |
| 3 | `powerColour(w, 'solar')`: green above 0, else muted | The same, for Solar in Power Flow and Total Solar |
| 4 | Lifetime "Charged" label is cyan | The same |
| 5 | `socColour`: red at or below 5 %, amber at or below the active reserve, else green | The ring and the top bar's battery % |
| 6 | Active reserve: 15509 in TOU, 15508 in Self-Consumption, 16001 otherwise (`reserves.py`) | `label.battery_reserve_tou`, `label.battery_reserve_self`, `label.battery_reserve_active`, chosen by `label.battery_operating_mode` |
| 7 | AC Power title "(AC type)" from the voltage band: 200–260 V "Single-Phase (230V Nominal)", 100–199 "Single-Phase (120V Nominal)", 380–420 "Three-Phase (400V Line-Line)", else "Unknown" | The same, from `701.LNV`; "--" with no voltage |
| 8 | Battery Status: OK green, Warning amber, Error red | The same, from `713.Sta` |
| 9 | Inverter pill: Running green, Fault red, anything else amber | The same, from `701.InvSt` |
| 10 | Top bar: Grid icon (red when `701.ConnSt` isn't Connected), direction mark (export ↑ green, import ↓ orange, idle – amber, under 5 W either way is idle), kW without a sign; Solar and Load icons, green above 0, kW; Battery icon and % coloured by `socColour`, mark ↑ charging, ↓ discharging, – idle (from the battery state); "Connected"/"Disconnected" with a dot for the page's link to the bridge | The same, built from the same SVG paths |
| 11 | Lifetime: always MWh, 2 decimals | The same |
| 12 | Device unreachable: a red banner "aGate unreachable: name", "Last reading HH:MM (Nm ago)"; cards keep the last good values, greyed, with that note; Battery and Grid words "Unknown (offline)", Solar and Home words "—" | The same, with "unreachable: device id". The last good values are kept by the page. |
| 13 | A "SunSpec" button in the top bar shows each row's source next to its label (`source-tag`), remembered in the browser | The same; the source stays on hover too |

**Battery state words:** Modbus Bridge's Power Flow word is from the sign (>0 Discharging, <0 Charging, 0 Standby); the Battery State tile is its `battery_state`, with Idle shown as "Standby" (`poller.py:602-603`). Ours: Power Flow from the sign of `714.DCW`; the tile from `label.battery_inverter_state`, "idle" shown as "Standby".

## 2. Setup

1. The project `.venv`.
2. The emulator on 127.0.0.1:5131; the bridge on 8128 (Security off); headless Chrome. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`; the dashboard key test covers the new keys (`701.DERMode`, `701.ConnSt`, the reserve labels) | All pass | Any fails |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | Screenshot at 1280 px, dark and light | Items 1–11 as in the table, values equal to `/points` | Any differs |
| T4 | SunSpec button on, then reload | Source tags shown next to labels, still shown after reload | Not shown or not kept |
| T5 | Stop the emulator while the page is open | Red "unreachable" banner with "Last reading HH:MM"; cards greyed with the last values; Battery and Grid "Unknown (offline)"; nothing shown as 0 that wasn't 0 | Values vanish, or no time, or a 0 |
| T6 | Start the page with the emulator already stopped | No last reading: every value "—", "No reading yet" | Any 0 |
| T7 | 390 px | One column, no sideways scroll | Overlap or scroll |
| T8 | Explorer, Quirks, Audit log, Settings | As before | Any broken |
| T9 | Rule 4 | No real address, serial, name or email | Any |
| T10 | Stop everything | 5131, 8128 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. DERMode on a real aGate: the emulator doesn't give it, so the Grid pill is left out there.
2. Modbus Bridge's other cards (forecast, energy flow, controls, history, events) and its card chooser.
3. Modbus Bridge's top-bar customising (`tbShow`, `tbOrder`).

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15; emulator 0.3.3 on 5131; bridge on 8128 (Security off); Chrome headless, driven by Playwright 1.47 from a scratch venv (not a project dependency).

**Found while running, and changed:**
1. The top bar's direction arrows were missing: the arrow's name was passed where its SVG path belonged. Fixed.
2. Offline, the Live Points still read "Charging" and "Running" at full colour. Modbus Bridge leaves that card bright; we grey it with the others (rule 8: a stale word must not read as now). The device bar's SoC and pills grey too.
3. Source tags in the tiles were upper-cased by the label style, and long ones ran into the next tile. Fixed.
4. With no reading at all, the banner said "the figures below are from then". It now says "No reading yet. The bridge keeps retrying."
5. The device bar greyed entirely offline (it is also a `card`); the grey rule is now for the dashboard's cards only.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `682 passed` (1 new: the page reads `714.DCW`, `701.DERMode`, `701.ConnSt`, `701.TotWhInj/Abs` and the per-mode reserves, and no longer `label.battery_power_fine`) |
| T2 | Pass | `All checks passed!`, 128 files already formatted |
| T3 | Pass | Dark and light at 1280 px. Against `/points`: battery −4300 W (`714.DCW`) "Charging" in green; grid 0 W "Neutral", top bar idle mark amber; solar 5100 W green; SoC 35 % ring green (reserve 20 %); active reserve 20 % from `label.battery_reserve_self` in Self-Consumption; AC Power "(Single-Phase (230V Nominal))" at 241.8 V; Status OK green; Inverter "Running" green; Lifetime all MWh (12.96, 6.34, 6.48, 4.61, 1.46), Charged cyan; tiles: SoC cyan (35 %, 30–79), Total Solar amber, Battery Power green. No Grid pill or Grid Status tile: the emulator gives no `701.DERMode` (PICS: not implemented). |
| T4 | Pass | SunSpec on: 41 source tags (`714.DCW`, `label.battery_reserve_self` …); after reload still 41 |
| T5 | Pass | Emulator stopped with the page open: "Unreachable: unit1 / Last reading 12:03 (5s ago). The bridge keeps retrying; the figures below are from then." and the bridge's reason; 7 cards greyed with "Last reading 12:03 (5s ago)", the last values kept (−3400 W, 241.8 V …); Battery and Grid "Unknown (offline)", Solar and Home "—"; top bar greyed, no arrows; "Connected" stays, as the page still reaches the bridge |
| T6 | Pass | A new page with the emulator stopped: "No reading yet. The bridge keeps retrying."; every value "—"; top bar "-- kW" |
| T7 | Pass | 390 px: one column, `scrollWidth` 390 |
| T8 | Pass | Explorer, Quirks, Audit log and Settings open with their content; no page errors |
| T9 | Pass | Only 127.0.0.1 and the emulator's MOCK serial in the screenshots; no address, name or email in the change |
| T10 | Pass | 5131, 8128 and 9333 free; the owner's 5120 and 8080 untouched |
