# Test plan: #51 part B, the control log as a CSV or JSON file

Status: written on 2026-12-09, before the code. Results in section 5.

## 1. Purpose

#51 item 4: download the control log with a date range, as franklinwh-modbus-bridge c7059a3 `GET /modbus-writes` does (`api/diagnostics_api.py`: `since`, `until` in Unix seconds, `limit`, `format=json|csv`, `X-Schema-Version`, an attachment). Direct Connect's export: not checked.

After this step:

1. `GET /api/v1/devices/<id>/control-log/export?since=&until=&limit=&format=csv|json` returns the newest `limit` rows (default and most 200,000) between `since` and `until`, oldest first, as an attachment, with `X-Schema-Version: 1`. It sits beside this bridge's own `GET /api/v1/logs/export`.
2. CSV columns: time, who, source, action, slug, address, values, reply, exception_code, before, asked, after, confirmed, status, error, detail, then `other` (any remaining fields, as JSON). JSON: schema version, bridge version, device, export time, filters, count, entries.
3. Serials and IP addresses are masked, as the Logs export masks them. MB's rows need no masking ("No serial or IP is in these rows"); ours can, because a trusted-network `who` names an address.
4. Logs → Writes gets **Export CSV** and **Export JSON** buttons, as Logs has **Export text** and **Export JSON**.
5. Needs the token, as every other endpoint; 404 with the reason when there is no control log (no `--settings`).

## 2. Setup

The project `.venv`; the mock unit, as `tests/test_writes_q6a.py`. QuickJS (pip `quickjs`, in a scratch venv) to parse the page's script, as node is not installed here.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Two writes, then CSV | 4 rows in order; address, `[700]`, reply `ok`; headers and file name | Missing column or wrong order |
| T2 | JSON, `limit=2`, `since` in the future | count 4; the newest 2 (the second write); 0 | Oldest kept, or filter ignored |
| T3 | `export()` with an IP in `who` and a serial in `error` | Both masked in CSV and JSON | Either readable |
| T4 | No token; no `--settings` | 401; 404 "No control log" | Anything else |
| T5 | The page | Has both buttons and the export call; its script parses (QuickJS), and a deliberately broken copy does not | Missing, or a parse error |
| T6 | Mutation checks: (a) no masking; (b) `limit` ignored | T3, T2 fail | They pass |
| T7 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. Clicking the buttons in a browser: the script is parsed, not run.
2. Direct Connect's export format: not checked.
3. Exports of more than a few rows: retention caps the table at 200,000.

## 5. Results

Run on 2026-12-09. All passed.

| # | Result |
|---|---|
| T1 | Pass. |
| T2 | Pass. |
| T3 | Pass: `no sign-in (<IP>)`, `Device <SERIAL> refused`. |
| T4 | Pass. |
| T5 | Pass: branch and main parse; the broken copy gives "SyntaxError: expecting ','". |
| T6 | Pass. (a) `test_export_masks_serials_and_addresses` fails; (b) `test_export_json_filters_and_limit` fails. |
| T7 | Pass: 755 passed; ruff clean; 160 files formatted; `mkdocs build --strict` clean. |
