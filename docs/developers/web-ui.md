# How the web page uses the API

The page (`/ui`) is one file, `src/modbus_bridge/ui/index.html`, with plain JavaScript and Chart.js 4.4.7 served by the bridge (`/ui/chart.js`). It holds no data: everything comes from the [REST API](rest-api.md). All its paths are relative to `<base href>`, which the bridge sets from Home Assistant's `X-Ingress-Path` (`api.py` `base_path`), so it works in the add-on's sidebar panel too.

## The refresh

`refresh()` runs once on load, then again after the device's poll interval (`interval` from `/devices`, at least 1 s; 5 s if none). Each refresh fetches:

| Always | `GET /devices`, then for the chosen device `GET /devices/{id}`, `/points` and `/point-info` |
|---|---|
| **Quirks** tab | `/devices/{id}/quirks` |
| **Home Assistant** tab | `/devices/{id}/ha-entities` |
| **Logs** tab, App log, Modbus or Integrations | `/logs`, when **Auto** is on or nothing is loaded yet |
| **Logs** tab, Writes | `/devices/{id}/control-log` |
| **Logs** tab, Audit | `/devices/{id}/user-quirks/audit` |
| **Settings** tab | `/devices/{id}/settings`, `/devices/{id}/modbus-client` and `/mqtt` |

A failed refresh shows a banner and greys the values, which stay as last fetched ("not live"). A 401 signs the page out and asks for the token again. The page does not use the event stream.

## Actions

| Button | Call |
|---|---|
| Settings → **Allow writes** | `PUT /devices/{id}/settings/allow_writes` `{value, reason}` |
| Settings → **Pause for …**, **Pause until** | `POST /devices/{id}/modbus-client/pause` `{minutes}` or `{until}`, and `reason` |
| Settings → **Resume now**, **Restart** | `POST .../modbus-client/resume`, `.../restart` |
| Logs → **Export text / JSON** | `GET /logs/export` with the tab's filter |
| Logs → Writes → **Export CSV / JSON** | `GET /devices/{id}/control-log/export` |

With Security on, the token is kept in the browser's session storage under `modbus-bridge-token`, so it is gone when the tab is closed, and sent as `Authorization: Bearer`.
