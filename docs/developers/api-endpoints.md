# REST endpoint reference

Generated from the bridge's OpenAPI schema by `tools/gen_api_reference.py`; do not edit by
hand. Every path starts with `/api/v1`. With Security on, every one but `/api/v1/health`
needs `Authorization: Bearer <token>` ([REST API](rest-api.md)). While the bridge runs, the
same schema is at `/openapi.json` and as a page at `/docs`.

| Method | Path | What it does | Query parameters |
|---|---|---|---|
| GET | `/api/v1/devices` | Every device: id, where it is, identity, ready, last error, refused, paused. | — |
| GET | `/api/v1/devices/{device_id}` | One device, with its chain of SunSpec models. | — |
| POST | `/api/v1/devices/{device_id}/command` | Write one point, `{slug, value}`; `dry` only checks. Logged before it is sent. | `dry` |
| GET | `/api/v1/devices/{device_id}/control-log` | Every write, refusal and change of the write setting, as kept on disk. | — |
| GET | `/api/v1/devices/{device_id}/control-log/export` | The control log as a file, as FranklinWH Modbus Bridge's `/modbus-writes`: the newest `limit` rows between `since` and `until`, oldest first; serials and IP addresses masked, as the Logs export (#51). | `since`, `until`, `limit`, `format` |
| GET | `/api/v1/devices/{device_id}/events` | Server-sent events: snapshot, then change, removed, device and command. | — |
| GET | `/api/v1/devices/{device_id}/ha-entities` | What Home Assistant is sent for each point: built by the publisher's own code, so the page shows exactly the entities, ids, topics and classes HA gets. | — |
| GET | `/api/v1/devices/{device_id}/modbus-client` | The Modbus client's state: this device's, or, bridge-wide, each device's. | — |
| POST | `/api/v1/devices/{device_id}/modbus-client/pause` | Pause the Modbus client: `{minutes}` or `{until}`, and a `reason`. | — |
| POST | `/api/v1/devices/{device_id}/modbus-client/restart` | Close the connection and check the device again; refused (409) while paused. | — |
| POST | `/api/v1/devices/{device_id}/modbus-client/resume` | Resume the Modbus client now. | — |
| GET | `/api/v1/devices/{device_id}/point-info` | Where each point is read, and what the PICS says. 503 until the device is ready. | — |
| GET | `/api/v1/devices/{device_id}/points` | Every point now (value, units, availability, quirks applied) and the Last Command. | — |
| GET | `/api/v1/devices/{device_id}/quirks` | The quirk sets matched and not matched, each quirk with its reason, source and state. | — |
| PUT | `/api/v1/devices/{device_id}/quirks/{item_id}/off` | Switch a quirk off for this device, with a reason. | `reason` |
| DELETE | `/api/v1/devices/{device_id}/quirks/{item_id}/off` | Switch a quirk back on. | `reason` |
| GET | `/api/v1/devices/{device_id}/registers` | Registers as the device gives them, with no quirk (`table`: holding or input). | `address`, `count`, `table` |
| GET | `/api/v1/devices/{device_id}/settings` | Allow writes (value, its source, whether it can change) and the writable points. | — |
| PUT | `/api/v1/devices/{device_id}/settings/allow_writes` | Set Allow writes: `{value: true\|false, reason?}`. Needs `--settings`. | — |
| GET | `/api/v1/devices/{device_id}/user-quirks` | Your own quirks for this device (needs `--user-quirks`). | — |
| GET | `/api/v1/devices/{device_id}/user-quirks/audit` | The audit log of your own quirks; `id` for one item. | `id` |
| POST | `/api/v1/devices/{device_id}/user-quirks/check` | Check a user quirk `{kind, item}` and preview it, without saving. | — |
| PUT | `/api/v1/devices/{device_id}/user-quirks/{kind}/{item_id}` | Save one of your own quirks; the item's `id` must match the path. | — |
| DELETE | `/api/v1/devices/{device_id}/user-quirks/{kind}/{item_id}` | Remove one of your own quirks. | `reason` |
| GET | `/api/v1/devices/{device_id}/user-quirks/{kind}/{item_id}/export` | One user quirk as a file, to share or keep. | — |
| GET | `/api/v1/devices/{device_id}/user-quirks/{kind}/{item_id}/versions` | Every saved version of one user quirk. | — |
| GET | `/api/v1/health` | The bridge is up, and its version. No device I/O; never needs a token. | — |
| GET | `/api/v1/logs` | The bridge's recent log lines, oldest first. | `limit` |
| GET | `/api/v1/logs/export` | The Logs tab's filter as a file, over every line kept (the database's with `--settings`, #56); serials and IP addresses masked (log_export.py). | `format`, `level`, `source`, `device`, `search` |
| GET | `/api/v1/modbus-client` | The Modbus client's state: this device's, or, bridge-wide, each device's. | `device_id` |
| POST | `/api/v1/modbus-client/pause` | Pause the Modbus client: `{minutes}` or `{until}`, and a `reason`. | `device_id` |
| POST | `/api/v1/modbus-client/restart` | Close the connection and check the device again; refused (409) while paused. | `device_id` |
| POST | `/api/v1/modbus-client/resume` | Resume the Modbus client now. | `device_id` |
| GET | `/api/v1/mqtt` | The MQTT publisher run in this process (`--mqtt`): broker, state and counts. | — |
