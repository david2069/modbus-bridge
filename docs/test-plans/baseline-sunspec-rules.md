# Test plan: baseline SunSpec rules, so the dashboard and chart work for any maker

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

The dashboard and the Power History chart read SunSpec 701–714 and FranklinWH labels only. The project's other test device (P1 step 9: models 1, 103, 120 and 160, maker `ExampleSolar`) shows "None of the dashboard's points are on this device" and an empty chart. This step is step 0 of the gap analysis: the first generic data, so a plain solar inverter shows cards and a chart.

The design already has the layer for it: L1 "Baseline SunSpec, always" (`docs/design.md` §1, layers table). It was never built.

| # | Change | Detail |
|---|---|---|
| 1 | Layer `baseline` | The lowest layer (L1). Its match is empty: it applies to every device. Vendor, model, firmware and user layers override it rule by rule, as they override each other. |
| 2 | Shipped set `quirk_sets/baseline-sunspec.json` | Always loaded, from the package. A `--quirks` directory that also holds it loads it once. Each rule can be switched off with `--quirk-off` (rule 9). |
| 3 | Formula language: `first(a, b, …)` | The first input that has a value; no value if none has (rule 8). Lets one rule read model 101, 102 or 103, whichever the device has. |
| 4 | Rule field `when` | A condition on the inputs. False, or an input missing, gives no value. It is not an error and is not logged as one; the trace says `when: false`. |
| 5 | Rule `base-solar-power` → `label.solar_total_power` | `first(103.W, 102.W, 101.W)` when `120.DERTyp == 4` (PV). SunSpec model 120 says the device is a PV inverter, so its AC output is solar. A hybrid (`DERTyp` 82, PV and storage) or a device without model 120 gives no value: its AC power is not solar alone. |
| 6 | Rule `base-solar-energy` → `label.solar_energy_total` | `first(103.WH, 102.WH, 101.WH)` under the same condition; a lifetime total. |
| 7 | Dashboard, AC Power card | Reads model 101, 102 or 103 where the device has no 701: voltage `PhVphA`, current `A`, frequency `Hz`, PF, VA, VAr. The AC type comes from the model number (101 single phase, 102 split phase, 103 three phase), which is exact. The **SunSpec** button shows the point actually read. |
| 8 | Not changed | Grid and home: no generic rule. A SunSpec meter's sign depends on where it is fitted, so a guess could show import as export. Battery: devices with 7xx already read 714. These stay missing (rule 8). |

The FranklinWH set already gives `solar_total_power` and `solar_energy_total` in its vendor layer, so an aGate keeps its readings; the baseline rules show as "overridden" there.

## 2. Setup

1. The project `.venv`.
2. The P1 step 9 simulator on 127.0.0.1:5132 (`scripts/sunspec_sim.py`); the bridge on 8129, Security off, no PICS, `--interval 2`.
3. The emulator on 127.0.0.1:5133 and a second bridge on 8130 with the FranklinWH set, for the regression check.
4. Headless Chrome via Playwright 1.47 in the scratch venv. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`; new tests for `first`, `when`, the baseline layer (matches any maker, overridden by a vendor rule, switched off by id), loading it once, and the two rules on the simulator over TCP | All pass | Any fails |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | Simulator + bridge 8129: `GET /points` | `label.solar_total_power` equals `103.W` of the same poll; `label.solar_energy_total` equals `103.WH` | Missing or different |
| T4 | `GET /quirks` on 8129 | The `baseline-sunspec` set applies (layer `baseline`), both rules active, with reason and source | Not listed or failing |
| T5 | Dashboard on 8129 for 30 s; screenshot dark and light | Cards: AC Power (Three-Phase), Solar (Total Solar), Lifetime Energy (Solar PV Total), Live Points (Total Solar); the chart's Solar line moves; battery, grid and home show no line, never 0 | "None of the dashboard's points", a 0, or a script error |
| T6 | 8129 with `--quirk-off base-solar-power` | `label.solar_total_power` has no value; the Solar line and its card go | Still a value |
| T7 | Emulator + bridge 8130 with the FranklinWH set | `label.solar_total_power` and `label.solar_energy_total` come from `fwh-n4` and `fwh-n6-total`; `/quirks` shows the baseline rules overridden; the dashboard as before | A baseline rule wins, or anything changed |
| T8 | 390 px on 8129 | No sideways scroll | Scroll or overlap |
| T9 | Rule 4 | No real address, serial, name or email in the change or screenshots | Any |
| T10 | Stop everything | 5132, 5133, 8129, 8130 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. Grid and home power for non-FranklinWH devices (item 8): needs a meter rule with a known fitting point. Until then the chart has no grid or home line for those devices.
2. Hybrid inverters (`DERTyp` 82) and battery models 124 and 802: solar is left missing there, and no battery rule is added yet.
3. Model 160 per-input (MPPT) rows on the Solar card.
4. A real non-FranklinWH device: the simulator follows the SunSpec model files only.

## 5. Results

Run on 2026-12-06 on macOS, Python 3.12.15; the simulator (`scripts/sunspec_sim.py`) on 5132 with the bridge on 8129 (Security off, no PICS, `--interval 2`); emulator 0.3.3 on 5133 with the bridge on 8130 (FranklinWH set, PICS SM-000028); Chrome headless via Playwright 1.47 from a scratch venv.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `698 passed` (14 new: `first`, `when` false and missing, the baseline layer for any maker, overridden by a vendor rule and back when that is switched off, an empty match required, loaded once with its directory, five cases of the shipped rules including a hybrid and no model 120, switch-off, the simulator end to end over TCP, `serve` always loading it, and the AC Power card's keys) |
| T2 | Pass | `All checks passed!`, 131 files already formatted |
| T3 | Pass | `103.W` 3681, `label.solar_total_power` 3681; `103.WH` 1234017, `label.solar_energy_total` 1234017; trace `w3: 103.W`, `der: 120.DERTyp PV`, `when: true` |
| T4 | Pass | Set `baseline-sunspec`, layer `baseline`, match `{}`; `base-solar-power` and `base-solar-energy` active, with reason and the SunSpec models source |
| T5 | Pass | After 30 s, dark and light: Power Flow Summary (Solar, Generating), AC Power (Three-Phase) from `103.PhVphA`, `103.A`, `103.Hz`, `103.PF`, `103.VA`, `103.VAr`; Solar AC Inputs (Total Solar); Lifetime Energy (Solar PV Total 1.23 MWh); Live Points (Total Solar); Power History with a Solar line (15 samples, 4358–4458 W). Battery, grid and home samples `null`, no line. No page errors |
| T6 | Pass | With `--quirk-off base-solar-power`: `label.solar_total_power` absent, rule `off`, energy rule still active; cards AC Power, Lifetime Energy and Power History; solar samples `null` |
| T7 | Pass | FranklinWH: `solar_total_power` from `fwh-n4`, `solar_energy_total` from `fwh-n6-total`; baseline rules `overridden`; dashboard cards as before (AC Power by voltage band, Single-Phase 230 V), chart battery 700, grid 0, home 731, Self-Consumption shading; no page errors |
| T8 | Pass | 390 px: `scrollWidth` 390 |
| T9 | Pass | The change and screenshots show 127.0.0.1, `ExampleSolar` and the simulator's placeholder serial only |
| T10 | Pass | 5132, 5133, 8129 and 8130 free; the owner's 5120 and 8080 untouched |
