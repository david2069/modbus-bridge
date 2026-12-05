# Test plan: the Quirks tab, laid out as a list of kinds

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

The owner (2026-12-05): "QUIRKS is a huge mess - maybe a sidebar hierarchy to help navigate or sub-tabs?". The tab was one long page of six wide tables. The agreed layout (Explorer-style):

| # | Change |
|---|---|
| 1 | A side list of kinds with counts: Quirk sets, Quirks, Raw readings, Rules, Constants, Write quirks. The choice is kept in this browser. On a phone it becomes a row of buttons |
| 2 | One short row per item: id, its point (or constant, or write base), a state pill (active, switched off, overridden, failing) and the first line of its reason |
| 3 | A row opens to every field: set and layer, point, register (table, address, type, word order), scale, units, label, "no value when", inputs, formula, latch, when, changes, state, error, the full reason and the source. Open rows stay open across refreshes |
| 4 | A set's Match in words ("Every device (baseline SunSpec rules)", "Made by A or B, model …, firmware … to …"), not JSON |
| 5 | One filter over every field; the side counts show "matching/all" while it is set; the box keeps its cursor while the page refreshes |

No change to the API or to what is applied.

## 2. Setup

The emulator on 5138; the bridge on 8135 with the FranklinWH set (the baseline set is always loaded); Playwright 1.47. The owner's 5120 and 8080 left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | pytest, ruff | All pass | Any |
| T2 | Open Quirks | Side list with counts; Quirks selected; short rows | Missing or a script error |
| T3 | Quirk sets | Match in words for both sets | JSON |
| T4 | Rules; open the first row; wait past a refresh | Still open; fields as in 1.3 | Closed or missing fields |
| T5 | Type "hilman" in the filter | Rows and side counts narrow; the box keeps focus | Focus lost or wrong counts |
| T6 | Dark, light, 390 px | Readable; no sideways scroll | Scroll |
| T7 | Stop everything | 5138 and 8135 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. Switching a quirk off from this tab (today through the user-quirks API); a later step.

## 5. Results

| # | Result | Output |
|---|---|---|
| T1 | Pass | `720 passed` (1 new: the page has the side list and the Match words); ruff clean |
| T2 | Pass | Quirk sets 2, Quirks 3 (selected), Raw readings 16, Rules 20, Constants 4, Write quirks 1 |
| T3 | Pass | `baseline-sunspec`: "Every device (baseline SunSpec rules)"; `franklinwh`: "Made by FranklinWH or FranklinWH Technologies Co., Ltd" |
| T4 | Pass | Open after 4.5 s: Set, Point `label.solar_total_power`, Label, Units, Inputs `w1 = 101.W; …`, Formula `first(w3, w2, w1)`, When `der == 4`, State overridden, Reason, Source |
| T5 | Pass | "Rules: 4 of 20"; side: Quirk sets 0/2, Quirks 0/3, Raw readings 4/16, Rules 4/20, Constants 4, Write quirks 0/1; focus kept |
| T6 | Pass | Dark and light; 390 px `scrollWidth` 390, kinds as buttons, fields stacked; no page errors. The guide's Quirks image is replaced with this layout (emulator serial, loopback only) |
| T7 | Pass | 5138 and 8135 free; the owner's 5120 and 8080 untouched |
