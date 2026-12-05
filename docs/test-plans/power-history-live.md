# Test plan: Power History chart, Live

Status: written on 2026-12-05, before the change; run the same day. All passed.

## 1. Purpose

The dashboard has no chart (owner, 2026-12-05: "why no charts, default is real-time"). This step adds Modbus Bridge's Power History card with its **Live** range. Stored ranges (1 h to 30 d) need a local database and come in a later step. Direct Connect's Analytics is queued as the target after that.

**Baseline:** franklinwh-modbus-bridge 22a050b:
- `templates/tabs/dashboard.html:1091-1260` (the card);
- `static/js/dashboard_tab.js` (`_liveHistory`, `MAX_LIVE_POINTS` 180, `_createChart`, `modeBackgroundPlugin`, `exportChartData`);
- `static/js/app.js:113-149` (`MODE_BG_COLORS`, `MODE_LEGEND_COLORS`);
- `static/js/chartjs-4.4.7.umd.min.js` (Chart.js 4.4.7, MIT).

| # | Modbus Bridge's code | This step |
|---|---|---|
| 1 | Chart.js 4.4.7, shipped with the bridge | The same file, unchanged, served by the bridge at `/ui/chart.js`. Nothing loads from outside. |
| 2 | Lines: Battery cyan `#06b6d4` filled, Grid red `#ef4444`, Solar amber `#f59e0b` filled, Home violet `#8b5cf6`; width 1.5, tension 0.3, no dots | The same, from `714.DCW`, `701.W`, `label.solar_total_power`, `label.home_load_power` |
| 3 | Overlays menu: SoC % lime, Ambient °C fuchsia, Cabinet °C yellow; dashed, on a right-hand 0–100 axis | The same, from `713.SoC`, `701.TmpAmb`, `701.TmpCab`; the choice is remembered in the browser |
| 4 | Background shaded by operating mode (TOU amber, Self-Consumption green, Emergency Backup red) with a small legend in the corner | The same, from `label.battery_operating_mode` |
| 5 | A dashed vertical line where the grid mode changes (from `701.DERMode`) | The same; none while the device gives no `701.DERMode` |
| 6 | y axis in kW, suggested ± the max discharge rate; x axis "Time (zone)"; tooltip in kW to 2 decimals, °C and % to 1 | The same; the rate from `702.WDisChaRteMaxRtg`, else ± 5000 W as Modbus Bridge |
| 7 | Live: a buffer in the page, the last 180 samples, emptied on a reload or a change of gateway | The same |
| 8 | Live samples every 2 s (a faster page poll) | **Differs:** one sample per page refresh, which follows the device's poll interval. The bridge doesn't read faster, so sampling faster repeats the same reading. |
| 9 | A sample takes whatever the store holds | **Differs (rule 8):** while the device is unreachable, the sample is empty, so the chart shows a gap, not the last value repeated. A value the device doesn't give is a gap, never 0. |
| 10 | Export CSV and JSON, the same columns (Time, Battery, Grid, Solar, Home, SoC, Ambient, Cabinet, Mode, Active Reserve) | The same, with the date and time to the second |
| 11 | Expand: the chart in a large dialog | The same |
| 12 | Range menu (Live, 30m … 30d, Range…), Scale, Compare, Events, the Modbus Sequencer tab | **Left out:** stored ranges need the database (a later step); Compare needs several gateways; Events has no store; the sequencer is a separate feature. Only "Live" is shown, not greyed-out choices. |

## 2. Setup

1. The project `.venv`.
2. The emulator on 127.0.0.1:5131; the bridge on 8128 (Security off), poll interval 2 s; headless Chrome via Playwright 1.47 in the scratch venv. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`; new tests: `/ui/chart.js` is served and is Chart.js 4.4.7; the page loads it from the bridge only | All pass | Any fails |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | Open the dashboard for 30 s; screenshot dark and light | The Power History card under Live Points, four lines, the mode shading and its legend, axes in kW and time | No chart, or a script error |
| T4 | Compare the last sample with `/points` | Battery, Grid, Solar and Home equal the API's values | Any differs |
| T5 | Overlays on (SoC, Ambient, Cabinet), then reload | Dashed lines on the right axis; the choice kept after reload | Not drawn or not kept |
| T6 | Export CSV and JSON | Files with the columns in item 10, one row per sample | Missing or wrong columns |
| T7 | Expand | The chart in a dialog; closes with the button and Esc | Doesn't open or close |
| T8 | Stop the emulator for 20 s, start it again | A gap while unreachable, no flat line and no 0; the lines carry on after | A 0 or a repeated value |
| T9 | Other tabs and back to the dashboard | The samples are kept; no new chart per refresh (one Chart instance) | Chart lost or duplicated |
| T10 | 390 px | The card fits, no sideways scroll | Overlap or scroll |
| T11 | Rule 4 | No real address, serial, name or email in the change or the screenshots | Any |
| T12 | Stop everything | 5131 and 8128 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. Stored history (1 h to 30 d), which needs the local database: the next step.
2. The real aGate: the owner checks it after the push.
3. Direct Connect's Analytics: queued in `docs/design.md`.

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15; emulator 0.3.3 on 5131; bridge on 8128 (Security off, `--interval 2`); Chrome headless, driven by Playwright 1.47 from a scratch venv (not a project dependency).

**Found while running, and changed:**
1. The plan said one sample per new `sequence`. The bridge raises `sequence` only when a value changes, so a steady reading would add no samples and squeeze the time axis. A sample is now taken at each page refresh (item 8).
2. "No samples yet." stayed over the chart: its `display: flex` overrode `hidden`. Fixed.
3. The mode shading ran one slot past the right edge of the plot (as in Modbus Bridge's plugin). It is now clipped to the plot.
4. The guide's screenshot was taken with the browser in UTC, so the axis title doesn't name the test machine's zone.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `684 passed` (2 new: `/ui/chart.js` is Chart.js v4.4.7 with its MIT notice and the page's only script source; the chart reads `714.DCW`, `701.W`, the solar and home labels, `713.SoC`, `701.TmpAmb`, `701.TmpCab`, `label.battery_operating_mode`) |
| T2 | Pass | `All checks passed!`, 129 files already formatted |
| T3 | Pass | After 30 s: 15 samples, 1 chart, legend Battery, Grid, Solar, Home; Self-Consumption shading with its "Self" legend; y in kW (± 5 kW from `702.WDisChaRteMaxRtg`), x "Time (zone)". Dark and light. No page errors. |
| T4 | Pass | Last sample battery −3200 W, grid 0, solar 4000, home 779; `/points` read just after: −3300, 0, 4000, 765, one poll later |
| T5 | Pass | Overlays on: legend adds SoC, Ambient, Cabinet; after reload `{soc, ambient, cabinet: true}` and the same legend |
| T6 | Pass | `power_history_live.csv` with header `Time,Battery (W),Grid (W),Solar (W),Home (W),SoC (%),Ambient (°C),Cabinet (°C),Mode,Active Reserve (%)`; `power_history_live.json` with `time … active_reserve_pct`; one row per sample |
| T7 | Pass | Expand: dialog open, 2 charts; Esc closes it and its chart (1 left); Close button closes it |
| T8 | Pass | Emulator stopped 20 s: samples `-3500, None × 9` (a gap, no 0, no repeat); after the restart `-2900, -2900, -2800, -2800` |
| T9 | Pass | Explorer, Quirks, Audit log, Settings and back: samples 26 → 31 (kept and still sampling), 1 chart, canvas 978 px wide |
| T10 | Pass | 390 px: `scrollWidth` 390, card 358 px |
| T11 | Pass | Screenshots show 127.0.0.1 and the emulator's MOCK serial only; the guide's in UTC; no address, name or email in the change |
| T12 | Pass | 5131, 8128 and 9333 free; the owner's 5120 and 8080 untouched |
