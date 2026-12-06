# Core-feature gap analysis: modbus-bridge against Modbus Bridge (MB) and Direct Connect (DC)

Date: 2026-12-05. Read-only review. Nothing was edited, run or connected.

Versions read:

1. This bridge: `/Users/Shared/dev/modbus-bridge`, main at 2d90beb plus the uncommitted Power History Live work (treated as done).
2. MB: `~/dev/franklinwh-modbus-bridge` at 22a050b (CHANGELOG 0.2.76).
3. DC: `~/dev/franklinwh-direct-connect-bridge` at 69cc898c.

Filter used (owner's rule): only what a user sees (screens, names, states, retries, what HA shows). The siblings' sync library parts (controllers, `to_thread`, library pins, the vendored reader's internals) are left out.

Labels used below:

- **G** = Generic. Any SunSpec or Modbus device benefits. Built on SunSpec models, the bridge's own data, or nothing device-specific.
- **G\*** = Generic in design, but in this bridge today it only gets data from the FranklinWH neutral labels (N1–N11). It needs a generic data source for other makers to be useful (see Summary item 3).
- **F** = FranklinWH-specific. Needs the 15000–17000 vendor registers, FranklinWH operating modes and reserves, aPower, smart circuits, generator, the FranklinWH cloud or the DC local API.

Sizes: **S** about a day or less, **M** a few days, **L** a week or more. Rough.

---

## 1. Summary

1. **The biggest gap is storage.** This bridge has no database (`pyproject.toml` has no store dependency; `docs/design.md` queue C2 is "not yet"). In MB, 12 of the generic features below read from SQLite: Power History ranges, Compare, Point History charts, Energy Flow, Events History, Bridge Status counters, Logs, Health reports, Alerts, Backup, Link stats and Energy Costs. DC's Analytics also reads only from its store. Nothing else on the chart path can start until the store exists.
2. **This bridge's strengths match or beat the siblings.** It has SunSpec discovery, PICS and implemented points, quirks as data with layers, user quirks with an audit log, raw register reads, Modbus client pause/resume/restart (matches MB `modbus_client_api.py`), several devices in one process, MQTT login/TLS/Supervisor discovery, and an MQTT last will. These are not gaps.
3. **A generic-data gap the owner should see (severity: high for non-FranklinWH users).** The dashboard and the new Power History only bind to SunSpec 7xx models (701, 702, 713, 714) and the FranklinWH labels (`label.solar_total_power`, `label.home_load_power`, `label.battery_operating_mode`): `src/modbus_bridge/ui/index.html:374-417` (`DASH`) and `:656` (`LIVE_KEYS`). The only shipped quirk sets are FranklinWH (`src/modbus_bridge/quirk_sets/`). So the project's own second test device (models 1, 103, 120, 160; `docs/test-plans/p1-step9-second-device.md`) gets "None of the dashboard's points are on this device" (`index.html:649`) and an empty chart. Energy Flow and Analytics need four power channels (solar, grid, battery, home). For a non-FranklinWH device there is no rule yet that fills them from 101–103, 160, 124 or meters 201–204. This is not wrong data in HA (HA gets the raw points), but every generic chart feature will be FranklinWH-only until it is fixed. I put it first in the build order.
4. **HA stale-data risk (severity: medium).** The bridge publishes no "bridge alive" device (heartbeat and problem sensor, as in MB `docs/user/alerts.md` and DC `docs/guide/home-assistant.md` "The bridge's own device"). The MQTT last will covers a process that dies (`src/modbus_bridge/mqtt.py:317`). It does not cover a process that hangs or a publisher that keeps its broker link but stops getting updates. In that case HA could show the last values as current with no warning. I did not test this. I am unsure whether the publisher's SSE follow loop (`mqtt.py:187-283`) marks devices offline when the API stops sending. This needs a test plan. `docs/design.md` lists it under "Left for later".
5. **HA is read-only today.** Only sensors are published. There is no `command_topic` in `src/modbus_bridge/mqtt_publisher.py`. Writes exist through the REST API only, for one SunSpec point pair (`src/modbus_bridge/write_sets/sunspec.json`: 704.WMaxLimPct and its enable). Two-way entities are queued as Q6.
6. **No logs viewer and no alerts.** Logs go to stdout only. The control log (`control-<id>.jsonl`, `src/modbus_bridge/writes.py:197`) is written but never shown. The Audit log tab only shows user-quirk changes (`index.html:1167`). There are no alerts, no notifications and no health report.
7. **Settings are CLI-only.** The Settings tab has "Allow writes" and the Modbus client (`index.html:1180-1264`). MQTT, devices, poll interval, retention, modules and users are all start-up options (`src/modbus_bridge/serve.py:340-386`). There is no MQTT status anywhere in the page (0 matches for "mqtt" in `index.html`).
8. **FranklinWH-only features in the siblings** (operating mode and reserve writes, aGate force-dispatch tuning, Smart Circuits, Generator, aPower BMS recordings, Grid & Inverter limits, cloud, DC cmdType console, 4G/Wi-Fi network panels) come last in the build order.

---

## 2. Table: MB baseline against this bridge

MB paths are under `src/franklinwh_bridge/` unless they start with `docs/`. DC paths are under `src/franklinwh_direct_connect_bridge/`. This bridge's paths are under `src/modbus_bridge/`.

### 2a. Storage, charts and history

| # | Feature | MB location | DC location | This bridge today | Gap | G/F, why | Depends on | Size |
|---|---|---|---|---|---|---|---|---|
| 1 | **Local metrics store** (SQLite, WAL, migrations, retention, rollup) | `store/db.py`; `store/metrics.py:19-23` (TTL 14 d, retention 30 d, raw 7 d then 5-min archive); Settings → Data & Backup (`templates/tabs/settings.html:2899`, `docs/user/ui/settings-data-backup.md`) | `db.py`; `docs/guide/energy-and-costs.md:11-60` (1 year default; full rate 10 days, then 5-min rows with min/max/count; "Keep for" 90 d / 1 y / 2 y / Forever; measured disk use) | None. Live samples kept in the page only (`ui/index.html:655-740`) | Everything: table, writer per poll, pruning, rollup, a settings card, a 503 "store off" answer | G: stores the bridge's own readings | Nothing. Design C2 | L |
| 2 | **Power History stored ranges** (30m…30d, Range…, Scale/bucket) | `templates/tabs/dashboard.html:1091-1276`; `static/js/dashboard_tab.js:328-400`; `api/admin.py` `GET /metrics`, `/metrics/export` | Dashboard Power History card | Live only (`docs/test-plans/power-history-live.md` item 12) | Range menu, Scale, custom From/To, stored series API, CSV/JSON export of a range | G\*: lines use 714.DCW, 701.W and two FranklinWH labels | 1, and step 0 for non-FranklinWH devices | M |
| 3 | **Compare** (one row per device, same scale and span) | `docs/user/ui/dashboard.md` "Compare"; `dashboard.html:1700+` ("Gateway Comparison") | — | Several devices are served (Q5), but there is no compare view | Compare panel | G | 1, 2 | S |
| 4 | **Point History + AC / DC metric charts** (any point, Live and History; one axis per unit) | `store/point_history.py`; `api/point_history_api.py` (`/series`, `/config`, `/storage`); `static/js/metrics_chart.js`; `templates/partials/metrics_chart_modal.html`; `docs/user/ui/dashboard.md` "AC and DC metrics charts" | — | None. The Explorer shows the current value only | Per-point recording (opt-in), a series API, a chart opened from AC Power, Battery and from any Explorer row | G: works on any SunSpec point; no labels needed | 1 | M |
| 5 | **Energy Flow (Sankey)** for a day, week, month or year; measured totals beside reconstructed arcs, with coverage | `gateway/energy_flow.py` (merit-order split); `api/energy_api.py` (`/flow`, `/totals`, `/battery-hours`); `static/js/sankey.js`, `energy_flow_card.js`; `dashboard.html:793` | `energy_flow.py`; Dashboard card; Analytics → Flow (`docs/guide/energy-and-costs.md:251-296`) | None | All of it | G\*: the maths is generic (solar + import + discharge = home + export + charge), but it needs four channels; today only FranklinWH supplies home and solar | 1, step 0 | M |
| 6 | **Events History** (alarm and status changes with how long each lasted; Fault/Warning/Info chips; source filter) | `store/alarms.py` (M701.Alrm, M714.PrtAlrms, M713.Sta, plus M701 grid mode); `api/admin.py` `GET /alarm-events`, `/events`; `dashboard.html:1455-1700`; `docs/user/ui/dashboard.md` "Events History" | — | None. The chart's dashed grid-mode line is live only (`index.html:664`) | Change detector per poll, an events table, the card and modal. For older devices: the Evt1/Evt2 bitfields of models 101–103 and 111–113 (MB does not cover these; aGate only) | G: SunSpec alarm and status points | 1 | M |
| 7 | **Bridge Status card** (uptime, quality, polls OK/stale/error, sanitised, DB samples, rejected, connection drops, recoveries, MQTT sent, last error) | `dashboard.html:209-277`; `store/stats.py`; `api/admin.py` `GET /stats` | Dashboard Diagnostics card | Device bar shows state and `last_error` (`index.html:954-988`); `GET /api/v1/devices` has `last_error` (`api.py` `_summary`) | Counters (in memory first) and the card; kept across restarts once 1 exists | G | Counters alone: none. Persisted: 1 | S |
| 8 | **Link stats** (per hour: requests, failures, reconnects, longest failed run) | `store/link_stats.py`; `api/gateways_api.py` `GET /gateways/{id}/link-stats` | Network → Link history, Drop-outs in the last 24 h (`templates/tabs/network.html`) | None | Hourly buckets and a view | G | 1, 7 | S |
| 9 | **Today's energy** on the dashboard (from lifetime counter deltas) | `api/energy_api.py` `/totals`; `gateway/energy_totals.py` | Dashboard Power Flow "Now / Today" toggle | Lifetime Energy card only (`index.html:401-406`) | Today's kWh per channel | G: lifetime Wh counters are SunSpec (701.TotWhInj/Abs, 714.DCWhInj/Abs, 103.WH) | 1 (a midnight baseline), site timezone (row 34) | S |

### 2b. Logs, health, alerts and notifications

| # | Feature | MB location | DC location | This bridge today | Gap | G/F, why | Depends on | Size |
|---|---|---|---|---|---|---|---|---|
| 10 | **Logs tab, App log** (level chips with counts, search, source, device, time span, auto-refresh, export text/JSON) | `templates/tabs/logs.html:22`; `static/js/logs_tab.js`; `api/diagnostics_api.py` `GET /logs`; `docs/user/ui/logs.md` | `templates/tabs/logs.html` ("Bridge log", Live/Paused); `logbuffer.py` | None. Logs go to stdout (`mqtt.py:423` `configure_logging`) | A log handler into a ring (then the store), an API, the tab with sub-tabs | G | Ring: none. Kept across restarts: 1 | M |
| 11 | **Logs → Writes** (every Modbus write as sent and as answered, who asked) | `store/modbus_audit.py`; `api/diagnostics_api.py` `GET /modbus-writes`; `logs.html:211` | Logs → Audit trail (all consequential controls) | Written to `control-<id>.jsonl` (`writes.py:197`), not shown. Audit log tab shows user-quirk changes only (`index.html:1167`) | A read API and a sub-tab. Could merge user-quirk audit, control log and pause/resume into one Audit sub-tab | G | 10 (tab shell) | S |
| 12 | **Logs → Health: daily health report** (green/amber/red with reason; workers, alerts, housekeeping, device link, unusual changes, grouped warnings) and **daily snapshots**; **weekly battery report** | `health_report.py`; `api/health_report_api.py`; `logs.html:261`; `docs/user/ui/logs.md` "Health" | `health_report.py`; `docs/guide/health-report.md` (also battery warranty and wear) | None | All of it | G: SoH from 713, link stats, logs. Warranty/wear inputs in DC are FranklinWH-cloud pre-filled (F part) | 1, 8, 10, 13 | L |
| 13 | **Alerts** (conditions that open and resolve: device unreachable, live data missing, some data missing, a bridge task stopped; events: command refused, write ignored); alert bar with acknowledge | `store/alerts.py`; `alert_monitor.py`; `api/alerts_api.py`; `docs/user/alerts.md` | `alerts.py` (shared field names with MB) | Offline banner on the dashboard for the selected device only (`index.html:628-634`) | Alert store, monitor, bar, ack, settings. "Some live data missing" in MB is tied to 15500–15509 (F); here it would be "a quirk reading failing" or "a model block failing" (G) | G (mostly) | 1 | M |
| 14 | **Bridge's own HA device** (Bridge problem + Bridge heartbeat) | `publish/bridge_device.py`; `docs/user/alerts.md` "The bridge's own device" | `docs/guide/home-assistant.md:302` | None (`docs/design.md` "Left for later") | The device and two sensors; HA can then catch a hung bridge. **See Summary item 4** | G | 13 for "problem"; heartbeat alone: none | S |
| 15 | **HA notifications** (persistent notification per alert, retries with back-off), **phone push with Acknowledge**, **auto-notify triggers** (device offline/online, off-grid start/end, SoC below/reaching, bridge started/stopped, scheduler), **status notices** | `alert_delivery.py`; `actionable.py`; `notify_triggers.py`; `status_notices.py`; `api/notify_api.py`; `static/js/notify_card.js` | `notify.py`, `notify_engine.py`, `notify_checks.py`, `notify_buttons.py` | None | All of it | G mostly: offline, SoC, off-grid (701 DERMode / connection state) are SunSpec. "Battery dispatch started" relies on the aGate's VPP state (F) | 13, 16 (an HA connection) | L |

### 2c. Home Assistant, MQTT and settings

| # | Feature | MB location | DC location | This bridge today | Gap | G/F, why | Depends on | Size |
|---|---|---|---|---|---|---|---|---|
| 16 | **HA instances + Home Assistant page** (read entities from HA, expose to the scheduler, check this bridge's entities in HA's registry: Not in HA / Disabled / Other id / Diagnostic) | `api/ha_api.py`; `templates/tabs/ha_entities.html`; `static/js/ha_entities_tab.js`; `docs/user/ui/home-assistant-page.md` | `templates/tabs/ha.html`; `ha_instances.py`; `ha_entities.py` | None | An HA connection (URL + token, or Supervisor), the page. The registry check alone is the most useful generic part | G | Supervisor token on the add-on (Q4) or a user token | M |
| 17 | **HA dashboard card YAML** (copy-paste card, never a guessed entity id) | `publish/dashboard_yaml.py`; `api/ha_api.py` `GET /dashboard-yaml` | `ha_dashboard.py` | None | Generator and a copy button | G | 16 for real entity ids | S |
| 18 | **MQTT settings in the page** (status, edit broker, test, detect broker, namespace, republish, unpublish, topics) | `api/mqtt_api.py`; `templates/tabs/settings.html:762`; `docs/user/ui/settings-home-assistant.md` "MQTT Broker" | `templates/tabs/mqtt.html` (also scans for other publishers on the broker) | CLI options only (`mqtt.py:399-413`); no MQTT state shown in the page | A status read-out first (S), then edit/test/republish (M). Keep the rule "password never returned by the API" (`docs/design.md` "Not copied") | G | Status: none. Editing: a settings store (`--settings` exists) | M |
| 19 | **Publishing groups** (choose which entities go to HA) | `api/groups_api.py`; `docs/user/ui/settings-home-assistant.md` "Publishing Groups" | MQTT tab entity groups | One rule: `enabled_by_default` (`mqtt_publisher.py:93`); every implemented point is published | Groups by SunSpec model or label, switchable, with clean removal | G | 18 | M |
| 20 | **Two-way HA entities** (number, select, button) | `publish/entities.py`, `publish/command_handler.py` | `docs/guide/home-assistant.md:218` "Controls (writable)" | Sensors only; REST write API for 704.WMaxLimPct (Q6a) | Command topics, read-back, the Q6 guards | G for SunSpec 704 points; F for modes and reserve | Q6 | M |
| 21 | **Devices at run time** (add, edit, remove, test, enable, default; poll interval) | `api/gateways_api.py`; `templates/tabs/settings.html:211`; `docs/user/ui/settings-site-gateways.md` | Settings → Gateways (`docs/guide/multi-gateway.md`) | `--devices FILE` and a restart (`docs/test-plans/q5-several-devices.md:38`) | Add/edit/remove in the page, a test probe (the bridge already has `probe.py`) | G | A settings store | M |
| 22 | **Setup wizard** (scan a subnet, probe, connect, publish to HA, demo) | `api/setup_api.py`; `static/js/setup_wizard.js`; `templates/partials/setup_wizard.html`; `docs/user/setup-wizard.md` | `setup_wizard.py`; `docs/guide/tour.md:7` | CLI first run with pre-flight checks (`docs/test-plans/v1-first-run.md`) | The web flow | G (the design's "Adding a device" flow, §2a) | 21 | L |
| 23 | **Feature modules on/off** (switching off also stops background work) | `api/modules_api.py`; `docs/user/ui/settings-admin.md` "Feature Modules" | — | None (design D7, D12.3 ask for it) | A module registry and the switches | G | The first optional module | S |
| 24 | **Users, roles, sign-in, sessions, login throttle, sign-in activity, break-glass recovery** | `api/users_api.py`; `api/auth.py`; `store/auth_sessions.py`; `login_throttle.py`; `recovery.py` | `security.py`; `tab_access.py` (custom roles per tab); `tls.py` (HTTPS); `docs/guide/security.md` | Security switch: off = trusted networks, on = API token (`security.py`; D12.2: accounts "later, if wanted") | Accounts and roles; HTTPS | G | 1 (users table) | L |
| 25 | **Backup and restore; database storage card; metrics archive/import/export** | `store/backup.py`; `api/admin.py` `/backup/*`, `/stats/storage`, `/metrics/archive`, `/metrics/import`, `/metrics/export` | Settings → Admin: storage, vacuum, backup/restore/download | None. The only state is files: token, user quirks, settings, control log | Backup of the store and the settings folder | G | 1 | M |
| 26 | **Support info** (redacted bundle: models, firmware, counts, settings, active user quirks; no serial, host or credentials) | `api/support_api.py` `GET /info`; `docs/user/ui/settings-admin.md` "Support info" | `install_identity.py`, `environment.py`; `docs/guide/tour.md` "Support info" | None (design U8 says "Support info lists the active user quirks") | Endpoint and a copy button | G | None | S |
| 27 | **Site timezone** (confirm on first visit; days and charts in the site's zone) | `api/gateways_api.py` `/system/timezone`, `/system/timezone/confirm`; `static/js/time_fmt.js` | `site_time.py`; `docs/TIMEZONES.md` | The chart uses the browser's zone (`index.html:672` `stamp`) | A site zone setting. Needed before "today" and day-based Energy Flow are right | G | None | S |

### 2d. Dashboard, Explorer and expert tools

| # | Feature | MB location | DC location | This bridge today | Gap | G/F, why | Depends on | Size |
|---|---|---|---|---|---|---|---|---|
| 28 | **Live Points config** (pick tiles, grouped, filter, reset) | `static/js/live_points_panel.js`; `docs/user/ui/dashboard.md` "Live Points" | Dashboard Live Points | Fixed 8 tiles (`index.html:407-415`) | A picker over all implemented points | G | None | S |
| 29 | **Customise cards** (hide, reorder, undo, reset) | `static/js/customise.js`; `templates/partials/customise.html` | `docs/guide/tour.md:185` | Fixed card list | Show/hide and order, kept in the browser | G | None | S |
| 30 | **Explorer: export models** (JSON/CSV, base-0/base-1/4xxxx addresses, redact serial, copy/download/Gist) | `templates/tabs/explorer.html`; `static/js/explorer_tab.js`; `api/admin.py` `GET /models/export`; `docs/user/ui/sunspec-explorer.md` "Exporting models" | — | Explorer has the model tree, point details, PICS status, address base (`index.html:1065-1130`); user-quirk export exists (`api.py:302`) | Model export with redaction | G | None | S |
| 31 | **Modbus reader tool** (raw `start:count`, models, one point, non-zero only, "match" a raw value to SunSpec points) | `api/reader_api.py`; `vendor/modbus_sunspec2_reader.py`; `docs/user/ui/sunspec-explorer.md` "Modbus reader" | Device tab raw console (F) | `GET /api/v1/devices/{id}/registers` exists (`api.py:218`), no page | A page for raw reads and the "match" helper, through the bridge's own connection (rule 7) | G | None | S |
| 32 | **Sequencer** (scripted Modbus reads and writes, saved sequences, import) | `templates/tabs/sequencer.html`; `static/js/sequencer_tab.js`; `api/admin.py` `/sequences*`, `/sequence/execute` | Terminal drawer (Advanced tools) | None | All of it; writes need the Q6 guards | G (raw Modbus), but risky | 31, Q6 | M |
| 33 | **System view** (site picture: grid, inverter, home, battery, solar with live flows) | `api/system_view_api.py`; `docs/user/ui/top-bar.md` "System view" | `system_view.py` | None | The diagram | G\* (needs the four channels) | Step 0 | M |
| 34 | **Simple user dashboard** (`/user`) | `templates/user.html`; `static/js/user_app.js` | — | None | A plain read-only page | G | None | S |
| 35 | **Multi-device health banner** (any enabled device not polling) and **Diagnostics modal / diagnose / healthcheck** | `dashboard.html:65`, `:140`; `api/gateways_api.py` `/diagnose`, `/healthcheck` | Health tab per-gateway panel (`templates/tabs/health.html`) | Banner for the selected device only (`index.html:628`) | Banner for all devices; a diagnose action | G | None | S |
| 36 | **Demo / mock device** | `gateway/mock_gateway.py`; `api/setup_api.py` `/demo` | `mockgw.py`; `docs/guide/multi-gateway.md:152` | None. Tests use the external emulator | An in-app demo device | G | 22 | M |
| 37 | **Modbus client pause / resume / restart** | `api/modbus_client_api.py` | Settings → Integrations → Modbus client | Done (Q7a; `api.py:411-443`, `index.html:1180`) | None | G | — | — |
| 38 | **Phase detection** (single, split, three phase; per-phase detail) | `api/gateways_api.py` `/detect-phases`; `dashboard.html:317-447` | — | "AC Power (type)" label (`index.html:464` `acType`) but no per-phase rows | Per-phase expand from 701 per-phase points or 2xx meters | G | None | S |

### 2e. Energy, automation and control

| # | Feature | MB location | DC location | This bridge today | Gap | G/F, why | Depends on | Size |
|---|---|---|---|---|---|---|---|---|
| 39 | **Solar forecast** (Open-Meteo, location, PV array, day totals, sensors) | `gateway/solar_forecast.py`; `api/solar_api.py`; `static/js/solar_forecast_card.js` | `solar_forecast.py`; `pv_size.py` | None | All of it. It is an outbound internet call (see Open questions) | G (not device-based) | Site location setting | M |
| 40 | **Energy Costs / tariffs / billing** (utility services, plans, TOU windows, this period, history CSV) | `api/tariff_api.py`; `templates/tabs/energy_costs.html`; `gateway/billing.py`, `rate_model.py`, `fixed_charges.py`, `demand.py` | `billing.py`, `billing_page.py`, `tariff_plans.py`, `rate_model.py`; Billing & Utilities tab | None | All of it | G: uses grid import/export energy (701 or meter models). DC's "Import from FranklinWH" is F | 1, 27 | L |
| 41 | **Wholesale spot price / dynamic prices** | `api/nem_api.py`; `gateway/aemo_nem.py`, `dynamic_pricing.py` | `aemo_nem.py`, `dynamic_price.py`, `price_series.py`; Prices tab | None | All of it | G but regional (Australian market) | 40 | M |
| 42 | **Scheduler** (time windows, conditions, triggers, priorities, conflicts, timeline, log, import/export) and **Automation constants** | `api/schedules_api.py`, `api/scheduler_api.py`; `gateway/scheduler*.py`; `templates/tabs/schedule.html`; `docs/user/scheduler/*` | `scheduler.py`, `scheduler_worker.py`, `sched_monitor.py`; Scheduler tab | None (design P5 lists a device-neutral scheduler) | The engine and page. Actions must use neutral labels (N7, N8) and the Q6 write list | G engine; actions F where they set FranklinWH modes or reserve | Q6, 20, 16 (HA conditions), 39/40 (optional conditions) | L |
| 43 | **Battery Control card** (Force Charge / Discharge / Standby / Release; W or %; duration; target SoC; revert timer; command log; dispatch outcomes sent → verified / not effective) | `dashboard.html:824-964`; `templates/tabs/controls.html`; `api/gateways_api.py` `/command`; `store/dispatch_outcomes.py`; `docs/user/ui/controls.md` | Control tab (via DC API and Modbus) | Write API for 704.WMaxLimPct only | Storage set-point writes and the card | Mixed: the writes are SunSpec model 704 (WSetEna, WSetMod, WSet) so G in principle; MB's tuning (V12 refuses WSetPct > 10 %, rating calibration, VPP revert timer) is F, and belongs in write quirks | Q6, 20 | M–L |
| 44 | **Operating Mode & Reserve** card | `dashboard.html:965-1030` | Dashboard Operating Mode card; Control tab | `label.battery_operating_mode` and reserve shown read-only (`index.html:386-389`) | Writes | F: FranklinWH modes and reserves (15507–15509, 16001, 17000 map) | Q6, the 17000 map (D12.4) | M |
| 45 | **Battery rating calibration** | `api/gateways_api.py` `/battery-rating`, `/battery-rating/calibration` | Settings → Automation "Derive from aPower" (F) | Rule R3 in the FranklinWH quirk set (design §3a) | Calibration UI | F mostly (an aGate X rating fault) | 43 | S |
| 46 | **Disclaimer gate** ("unofficial software") | `api/disclaimer_api.py`; `static/js/disclaimer_gate.js` | Settings → General "legal disclaimer" | None | A first-visit notice | G | None | S |

---

## 3. Table: DC extras beyond MB

Only features MB does not have, or where DC goes clearly further. DC paths are under `src/franklinwh_direct_connect_bridge/`.

| # | Feature | DC location | This bridge today | Gap | G/F, why | Depends on | Size |
|---|---|---|---|---|---|---|---|
| 1 | **Analytics tab** (the owner's long-term target). Calendar periods: Day (5-min), Day (hourly), Week, Month, Year, Lifetime, Custom; From/To within a day; ‹ › and Today. Chart ▾: Line, Area, Bars, Bars stacked, Flow. kWh per slot summed from power samples, with a coverage caption. Cards: Solar, Home, Grid in/out, Battery in/out, Self-sufficiency, Solar used on site, Battery cycles, Avg SoC, History span. "Show range" (peak, median, low). Colours dialog. Export ▾ | `templates/tabs/analytics.html` (438 lines; chart menu `:19-60`, Flow `:163`, stats strip `:227`); `docs/guide/energy-and-costs.md:67-155` | None | All of it. Leave out the Cloud source (F) | Local part G\*: needs the four channels, SoC (713) and battery capacity (713.WHRtg or a setting) | 1 (MB table) with DC's longer retention, 5 (MB), 27 (MB), step 0 | L |
| 2 | **Analytics → Explain** (trends and suggestions for the period) | `analytics_insights.py` (uses the external `franklinwh-ha-cloud-analytics` package; its docstring) | None | All of it | Unsure: the inputs are generic, but it depends on a FranklinWH-named package and DC's Automation and tariff. Treat as F until that package is read | DC 1, MB 40 | M |
| 3 | **Longer retention with rollup** (1 year default; full rate 10 days, then 5-min rows keeping avg, min, max, count; Keep for 90 d / 1 y / 2 y / Forever; measured MB per day) | `db.py`; `docs/guide/energy-and-costs.md:11-60` | None | Shape of MB row 1 | G | — (part of MB row 1) | +S on MB row 1 |
| 4 | **Health tab** (per-device panel: online, latency, Modbus Up/Down/Not probed, MQTT, writes enabled, Refresh) | `templates/tabs/health.html` | Device bar shows live/paused/unreachable and `last_error` | A per-device panel with MQTT and write state | G (its Firmware sub-tab is F: aPower tree) | MB 7, 18 | S |
| 5 | **Network tab, generic parts**: topology diagram (bridge → device, MQTT, HA, web UI, coloured by state); drop-outs in the last 24 h from the bridge's own polls; link history | `templates/tabs/network.html`; `docs/guide/tour.md` "Network" | None | Topology and drop-outs | G for these parts. Wi-Fi/Ethernet/4G, AWS IoT, CloudFront PoP map and the DC ping are F | MB 8 | M |
| 6 | **Logs → Audit trail** (every consequential control: source, detail, result) | `templates/tabs/logs.html`; `docs/guide/tour.md` "Logs" | Two separate stores: user-quirk audit (shown) and control log (not shown) | One merged audit view | G | MB 10, 11 | S |
| 7 | **Security extras**: roles and custom roles per tab, HTTPS port with a self-signed CA or own certificate, HA ingress users | `security.py`, `tab_access.py`, `tls.py`; `docs/guide/security.md` | Security switch and trusted networks (matches DC's "off" mode, D12.2 note) | Roles and HTTPS | G | MB 24 | L |
| 8 | **Support info install identity** (random install id, install type, OS, Python, versions) | `install_identity.py`, `environment.py` | None | Part of MB 26 | G | MB 26 | S |
| 9 | **Advanced tools gate** and **Terminal drawer** | `docs/guide/tour.md` "Terminal", Settings → Admin | "Show sources" toggle (`index.html:419`) | A gate for expert pages (reader, sequencer) | G | MB 31, 32 | S |
| 10 | **Smart Dispatch / HEMS** (24-hour battery plan from tariff, forecast and load forecast; creates schedules; Shadow first) and **load forecast**, **battery wear** | `smart_dispatch.py`, `load_forecast.py`, `wear.py`, `hems_setup.py`; `docs/guide/hems/` | None | All of it | G in principle (labels, tariff, forecast); DC's wear inputs are pre-filled from the FranklinWH cloud (F part) | MB 39, 40, 42, 43 | L |
| 11 | **Battery tab BMS recordings** (per-cell voltages and temperatures, scheduled recordings, charts) | `bms_record.py`; `templates/tabs/battery.html` | None | — | F as built (aPower cells through the DC API). A generic version could use SunSpec battery models 802–805 where a device implements them (not checked on any device) | MB 1 | L |
| 12 | **Smart Circuits, Generator, Grid & Inverter limits, Device cmdType console, FranklinWH Cloud, off-grid details, VPP monitor** | `circuits.py`, `generator.py`, `templates/tabs/grid.html`, `templates/tabs/device.html`, `cloud_*.py`, `offgrid_details.py`, `vpp_monitor.py` | None | — | F: all use the DC local API, the cloud or aGate-only state. (Export limits do exist in SunSpec 704; a generic "grid export limit" would be its own G feature) | — | — |
| 13 | **MQTT scan for other publishers** on the same broker | `templates/tabs/mqtt.html` | None | A one-off scan and warning | G | MB 18 | S |

---

## 4. Proposed build order

Each step ships on its own and gets its own yes and test plan (CLAUDE.md rules 1 and 3). Generic first. The chain follows `docs/design.md` queue C (C2 → C3 → C4) and slots the other generic work around it.

### Stage A: make the charts generic, then store

1. **Step 0: generic data for the dashboard and charts.** A baseline SunSpec rule set (as data, through the existing evaluator) that fills the four channels and battery fields from what the device has: solar from 101–103 W or the 160 module sum; grid from a 201–204 meter; battery from 714 or 124/802; home from the balance only where all three exist, otherwise missing (rule 8). Let the dashboard cards and the Live chart fall back to these. Done when the step-9 test device shows cards and a chart. Depends on nothing. Size M. (MB rows 2, 5, 33; DC 1.)
2. **Site timezone setting.** One setting, used by the chart axis and later by "today" and day-based flows. Size S. (MB row 27.)
3. **C2: SQLite store** for samples with retention and pruning, plus a Data card in Settings (size on disk, retention, on/off). Use DC's shape: full rate for N days, then 5-min rows with avg/min/max/count. Size L. (MB row 1; DC 3.)
4. **C3a: Power History ranges** (30m–30d, Range…, Scale, export) from the store. Size M. (MB row 2.)
5. **Bridge Status card and counters**, kept in the store. Size S. (MB rows 7, 35.)
6. **C3b: Energy Flow (Sankey)** for a day, week, month or year, with measured totals and coverage; **Today's energy** on the dashboard. Size M. (MB rows 5, 9.)
7. **C3c: Events History** from SunSpec alarm and status points (701, 713, 714 first; then 101–103 Evt bitfields). Size M. (MB row 6.)
8. **Point History + AC/DC metric charts**, opened from the cards and from any Explorer row. Size M. (MB row 4.)
9. **Compare** across devices. Size S. (MB row 3.)
10. **C4: Analytics**, modelled on DC's Local view only (periods, chart types incl. Flow, kWh from samples with coverage, cards, Show range, export). Explain left out until its package is read. Size L. (DC 1.)

### Stage B: logs, health and HA visibility (generic)

11. **Logs tab** with sub-tabs: App log (ring, then kept in the store), and one **Audit** sub-tab that merges the control log, pause/resume and user-quirk changes. Size M. (MB rows 10, 11; DC 6.)
12. **Bridge's own HA device**: heartbeat first (no dependency), problem sensor after step 13. Closes Summary item 4. Size S. (MB row 14.)
13. **Alerts**: monitor (device unreachable, live data missing, a quirk or model block failing, a bridge task stopped), alert bar, acknowledge. Size M. (MB row 13.)
14. **Health tab and daily health report** with link stats and drop-outs. Size L. (MB rows 8, 12; DC 4, 5.)
15. **Support info** (redacted bundle, install identity, active user quirks). Size S. (MB row 26; DC 8.)

### Stage C: settings, HA and admin (generic)

16. **MQTT in the page**: status first, then edit, test, republish, unpublish, namespace. Size M. (MB row 18.)
17. **Publishing groups.** Size M. (MB row 19.)
18. **HA connection + Home Assistant page** (registry check of this bridge's entities, dashboard card YAML, exposing HA entities). Size M. (MB rows 16, 17.)
19. **HA notifications and auto-notify triggers** (offline/online, SoC thresholds, off-grid, bridge started/stopped). Size L. (MB row 15.)
20. **Devices at run time**, then the **setup wizard** (scan, probe, confirm, as design §2a). Size M then L. (MB rows 21, 22.)
21. **Feature modules on/off.** Size S. (MB row 23.)
22. **Backup and restore** of the store and settings folder. Size M. (MB row 25.)
23. **Users and roles; HTTPS.** Only if the owner wants accounts (D12.2). Size L. (MB row 24; DC 7.)
24. **Small UI items**, any order: Live Points picker, Customise cards, model export, Modbus reader page, phase detail, all-device banner, `/user` page, disclaimer. Each S. (MB rows 28–31, 34, 35, 38, 46.)

### Stage D: writes and automation (generic SunSpec first)

25. **Q6: two-way HA entities** for the SunSpec write list, with the guards in design Q6. Size M. (MB row 20.)
26. **Battery Control on SunSpec 704** (storage set-point), with any aGate tuning as write quirks. Size M–L. (MB row 43.)
27. **Scheduler** on neutral labels and the write list, with Automation constants. Size L. (MB row 42.)
28. **Solar forecast**, **Energy Costs / tariffs**, **spot prices**. Each M–L, only if the owner accepts outbound calls. (MB rows 39–41.)
29. **Sequencer** behind an Advanced tools gate. Size M. (MB row 32; DC 9.)
30. **Smart Dispatch / HEMS.** Size L. (DC 10.)

### Stage E: FranklinWH-specific

31. **Operating Mode & Reserve writes** (17000 map, D12.4). Size M. (MB row 44.)
32. **aGate dispatch tuning and rating calibration** as quirks. Size S–M. (MB rows 43, 45.)
33. Anything from DC 11–12 (BMS cells, Smart Circuits, Generator, Grid limits, cloud), only if the Modbus side can supply it. Most cannot: they use the DC local API or the cloud.

Dependency chain, in short: Step 0 → timezone → SQLite store → Power History ranges → Energy Flow → Events History → Point History → DC Analytics. Separately: Logs → Alerts → bridge HA device (problem) → Health report → Notifications. Writes: Q6 → Battery Control (704) → Scheduler → HEMS.

---

## 5. Open questions

Only points the code and docs do not answer. Where I looked is given for each.

1. **Generic channel mapping (step 0).** Should non-FranklinWH devices get a baseline SunSpec rule set that fills solar, grid, battery and home, or should the dashboard bind to raw SunSpec points directly? Looked in: `docs/design.md` §3 (N1–N11 list FranklinWH sources only), `src/modbus_bridge/quirk_sets/` (FranklinWH files only), `ui/index.html:374-417`.
2. **Store library.** Async rule (CLAUDE.md) versus `sqlite3`. Is `aiosqlite` acceptable as a new dependency, or `sqlite3` in a worker thread? Looked in: `pyproject.toml` (no store dependency), `docs/design.md` C2 (says SQLite, no library).
3. **Retention default.** MB keeps 30 days (`store/metrics.py:20`); DC keeps 1 year with a 10-day full-rate window. Design C2 says only "a retention limit". Which default?
4. **What goes in the store.** C2 says "power samples and log lines". Should it also hold every implemented point (DC keeps every number it read; MB keeps 13 columns plus opt-in Point History)? This decides disk use. Looked in: `docs/design.md` C2, MB `store/point_history.py` docstring, DC `docs/guide/energy-and-costs.md:20-35`.
5. **Outbound internet calls.** Solar forecast (Open-Meteo), spot prices and the HA Companion push all call out. Is that acceptable for this bridge? Design P5 lists "tariffs, alerts and diagnostics" but says nothing about outside services. Looked in: `docs/design.md` P5, Q1–Q6.
6. **HA connection.** Notifications and the HA page need a token to HA's REST/WebSocket API (or the Supervisor on the add-on). The design covers MQTT only (D8, Q1, Q4). Is a second HA link wanted?
7. **Hung-bridge behaviour in HA.** Does the publisher mark devices offline when the API stops sending SSE events without closing? I could not tell from `mqtt.py:187-283` without running it. This decides how urgent step 12 is.
8. **Analytics → Explain.** It uses the external `franklinwh-ha-cloud-analytics` package (DC `analytics_insights.py`). I did not read that package, so I cannot say whether it is generic. Is Explain in scope for C4?
9. **Events for legacy models.** MB only maps 7xx alarm points. Should Events History also decode the Evt1/Evt2 bitfields of models 101–103 and 111–113? Looked in: MB `store/alarms.py`.
10. **Users.** D12.2 says accounts come "later, if wanted". Is step 23 wanted at all?
