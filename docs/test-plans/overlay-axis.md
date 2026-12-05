# Test plan: the overlays' right-hand axis

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

Seen by the owner on a real aGate X (2026-12-06): with Overlays on, SoC 31 % was drawn at about −1.9 kW, because the overlays' 0–100 axis was never shown. Modbus Bridge (`dashboard_tab.js` at 22a050b, lines 720–726 and 1504) shows that axis on the right while at least one overlay has data.

Change: the same. The axis `y2` (0–100, no grid lines over the chart) is shown while an overlay is on and has a value, and hidden otherwise.

## 2. Setup

The emulator on 127.0.0.1:5134; the bridge on 8131 with the FranklinWH set, `--interval 2`; headless Chrome via Playwright 1.47. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`; ruff | All pass, no problems | Any |
| T2 | Overlays off | No right-hand axis | An axis shown |
| T3 | SoC, Ambient and Cabinet on | A right-hand axis 0–100; the SoC line sits at its value on that axis; also in Expand | No axis, or the line off its value |
| T4 | All overlays off again | The axis goes | Still shown |
| T5 | Stop everything | 5134 and 8131 free; 5120 and 8080 untouched | Any |

## 4. Not covered

The real aGate: the owner checks it after the merge.

## 5. Results

Run on 2026-12-06: emulator 0.3.3 on 5134, the bridge on 8131 (FranklinWH set), Chrome headless via Playwright 1.47.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `698 passed`; ruff clean |
| T2 | Pass | Overlays off: `y2.display` false, axis width 0 |
| T3 | Pass | All three on: `y2.display` true, axis 0–100; the SoC point (33 %) is drawn within 1 px of 33 on that axis; Expand shows the axis too |
| T4 | Pass | All off again: `y2.display` false |
| T5 | Pass | 5134 and 8131 free; the owner's 5120 and 8080 untouched |
