# Test plan: the Home Assistant tab, and display precision

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

The owner (2026-12-06): "MQTT HA ENTITIES MAPPING / VIEW". Modbus Bridge has a Home Assistant page (`static/js/ha_entities_tab.js`, 22a050b) listing the entities it sends. This step adds that view, and display precision from Direct Connect.

| # | Change | Detail |
|---|---|---|
| 1 | `GET /api/v1/devices/{id}/ha-entities` | Built by the publisher's own code (`DiscoveryPublisher.discovery`), so it shows exactly what HA is sent: entity name, unique id, config, state and availability topics, device class, state class, unit, decimals, category, enabled by default, and the state text now. Also the HA device (name, identifiers, maker, model, firmware) and its availability topic |
| 2 | Home Assistant tab | The HA device; a filter (name, point, id); All / Enabled by default / Disabled by default / Diagnostic / No value now; counts; "Show topics". Says whether this bridge publishes (`--mqtt`) or not |
| 3 | `suggested_display_precision` | Per HA unit, as Direct Connect `publish/entities.py` (after its #114, SoC shown as 99.789474): %, °C, V, A, Ah 1; W, VA, var, Wh, s 0; kW, kWh, Hz 2. Only a suggestion: the value sent is unchanged, and the user's own setting in HA wins. Unique ids and entity ids do not change |
| 4 | Not in this step | MB's registry check (Not in HA, Disabled, Other id) needs a link to HA itself (open question 5 of the gap analysis). The bridge's own HA device (heartbeat, problem) is the next step |

Icons: Direct Connect sets none (except Bridge Version) and lets HA's device class choose; this bridge does the same, so nothing changes.

## 2. Setup

amqtt 0.12.1 (scratch venv) on 127.0.0.1:18833; the emulator on 5137; the bridge on 8134 with the FranklinWH set, PICS SM-000028 and `--mqtt`; Playwright 1.47. The owner's 5120 and 8080 left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | pytest, ruff | All pass | Any |
| T2 | Read every retained config from the broker; compare with `/ha-entities` | Same config topics; unique id, decimals and enabled by default equal for every one | Any difference |
| T3 | The tab, dark and light; filter "soc" while it refreshes; Diagnostic; Enabled by default | HA device shown; counts; the filter keeps its cursor; rows as filtered | Missing, or a script error |
| T4 | 390 px | No sideways scroll | Scroll |
| T5 | Stop everything | 5137, 8134, 18833 free; 5120 and 8080 untouched | Any |

## 4. Results

| # | Result | Output |
|---|---|---|
| T1 | Pass | `714 passed` (3 new: the rows equal the discovery configs, SoC battery/%/1 decimal, Model 1 diagnostic, the token, the page's tab; precision by unit); 2 tests updated for the new field; ruff clean |
| T2 | Pass | 453 configs on the broker, 453 rows, same topics, 0 mismatches; SoC config `battery`, `%`, `suggested_display_precision` 1, `measurement` |
| T3 | Pass | "453 of 453 entities shown; 108 enabled by default, 345 disabled by default, 6 diagnostic, 2 with no value now"; HA device "FranklinWH aGate X <last 8 of serial>"; filter "soc": State of Charge, 713.SoC, battery · measurement, %, 1, yes; focus kept; no page errors |
| T4 | Pass after a fix | First run: 459 px (the HA device's long ids did not wrap). Now they wrap: 390 px |
| T5 | Pass | See the bridge-device plan, which ran next on the same servers |
