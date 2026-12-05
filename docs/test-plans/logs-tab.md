# Test plan: the Logs tab

Status: written on 2026-12-06, before the change; run the same day. All passed.

## 1. Purpose

The owner (2026-12-05): "There should be multiple sub-tabbed logs: app, modbus, integrations, etc - there are ZERO". This step copies Modbus Bridge's Logs tab.

**Baseline:** franklinwh-modbus-bridge 22a050b:
- `templates/tabs/logs.html` (sub-tabs, level chips, filter bar, table, pagination);
- `static/js/logs_tab.js` (filters, Auto refresh, export);
- `main.py` `LogBufferHandler`;
- `api/admin.py` `GET /logs`;
- `api/diagnostics_api.py` and `support/log_export.py` (export, serials and IPs masked).

| # | Modbus Bridge | This step |
|---|---|---|
| 1 | Sub-tabs App log, Battery-control writes, Health | **App log, Modbus, Integrations, Writes, Audit** (the owner's list). Modbus and Integrations are the App log narrowed to those loggers. Writes is this bridge's control log. Audit is the old Audit log tab (user quirks), which moves here. Health needs the store: later |
| 2 | Level chips with counts; a click filters to that level | The same |
| 3 | Search, level, gateway (several gateways only), source; Auto (5 s); Refresh | The same, with "device" for gateway. Auto fetches at each page refresh, which follows the poll interval |
| 4 | Time range (1 h … 30 d, custom) over lines kept in SQLite | **Left out:** there is no store yet. Lines are kept in memory, the latest 2000 (the tab's own limit in Modbus Bridge), and a restart clears them. The tab says so |
| 5 | Table: time (zone), level, source, message; newest first; 100 a page, 50/100/200/500 | The same; level and source hide on a phone, as Modbus Bridge |
| 6 | Export text and JSON of the current filter, serials and IPs masked, loopback kept | The same: each device's serial (and its last 8 characters) and host, then any IPv4 address except 127.x |
| 7 | API `GET /api/logs`, `GET /api/diagnostics/logs` | `GET /api/v1/logs`, `GET /api/v1/logs/export`; `GET /api/v1/devices/{id}/control-log` for Writes. All need the token when Security is on |

## 2. Setup

The emulator on 127.0.0.1:5135; the bridge on 8132 with the FranklinWH set, `--interval 2`, `--settings` in a scratch folder (so Writes has a log), `--user-quirks` in a scratch folder (so Audit has a log); headless Chrome via Playwright 1.47. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`: the buffer (fields, device from "Device X", ring size, exceptions), the filter, masking (serial, its last 8, host, other IPs, loopback kept), the three endpoints and the token | All pass | Any |
| T2 | ruff | No problems | Any |
| T3 | Open Logs; screenshot dark and light | Five sub-tabs; chips with counts; the start-up lines, newest first, time in the browser's zone | Missing, or a script error |
| T4 | Chips and filters: WARNING chip, search, source; Modbus and Integrations sub-tabs | Each narrows the table to the matching lines only | Wrong lines |
| T5 | Type in Search while Auto is on, for 10 s | The cursor and text stay; new lines arrive | The box loses focus or text |
| T6 | Export text and JSON | Files with the filtered lines; the emulator's serial and any non-loopback IP masked | Unmasked serial or IP |
| T7 | Writes and Audit sub-tabs | Writes: the control log (after one allowed-writes change); Audit: the user-quirk log | Empty or an error |
| T8 | 390 px | No sideways scroll; level and source columns hidden | Scroll |
| T9 | Rule 4 | No real address, serial, name or email in the change or screenshots | Any |
| T10 | Stop everything | 5135 and 8132 free; 5120 and 8080 untouched | Any |

## 4. Not covered

1. Lines kept across a restart, and time ranges: need the store (queue C2).
2. Health (daily report): later, after the store.
3. The MQTT publisher run as its own process (`modbus-bridge publish`): its lines are not in this bridge's Logs tab; with `--mqtt` they are.

## 5. Results

Run on 2026-12-06: emulator 0.3.3 on 5135, the bridge on 8132 (FranklinWH set, `--settings` and `--user-quirks` in scratch folders, `--interval 2`), Chrome headless via Playwright 1.47.

**Added while running**, from a read of Modbus Bridge's issues and changelog:
1. A line logged with `console_only` never reaches the tab (MB #460, a generated password kept in its log store). This bridge logs no secret today; the flag is there for when one is.
2. Only a strict `Device <id>:` prefix files a line under a device (MB 0.2.40, a loose guess made up a gateway id).

| # | Result | Output |
|---|---|---|
| T1 | Pass | `708 passed` (10 new: buffer fields, device prefix, ring size, traceback, `console_only`, one buffer only, the filter, masking with loopback kept, the token on all three endpoints, export as text and JSON, control log off without `--settings`, the page's tab and sub-tabs) |
| T2 | Pass | ruff clean |
| T3 | Pass | Sub-tabs App log (selected), Modbus, Integrations, Writes, Audit; chips DEBUG 0, INFO 6, WARNING 3, ERROR 0, CRITICAL 0; 9 lines newest first; header "Time (UTC)"; dark and light; no page errors |
| T4 | Pass | WARNING chip: 3 lines, all WARNING; search "implemented": 1 line; source `__main__`: only it; Modbus: `service`, `implemented` only; Integrations: "No lines yet." (no MQTT in this run) |
| T5 | Pass | Typed "Devi" with Auto on, waited 10 s: the box kept focus and text |
| T6 | Pass | `modbus_bridge_log.txt` and `.json`; the emulator's serial not in either, `<SERIAL>` in both |
| T7 | Pass | Writes: both "Allow writes" changes, newest first, with who, before/after and reason; Audit: "No changes yet." |
| T8 | Pass | 390 px: `scrollWidth` 390; level and source columns hidden |
| T9 | Pass | Screenshots show 127.0.0.1 and the emulator's MOCK serial only; the exports masked it |
| T10 | Pass | 5135 and 8132 free; the owner's 5120 and 8080 untouched |
