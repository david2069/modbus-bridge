# REST API

Every path starts with `/api/v1` ([endpoint reference](api-endpoints.md)). While the bridge runs, the OpenAPI schema is at `/openapi.json` and the Swagger page at `/docs`.

## Sign-in

With Security off (the default), the API answers requests from trusted networks (this computer and the private ranges) without a token, and others get 403. With Security on, every path but `/api/v1/health` needs `Authorization: Bearer <token>`, a token from `--token-file`; without a valid one the answer is 401 ([Security](https://github.com/david2069/modbus-bridge/blob/main/INSTALL.md#security)). Code: `security.py`, `api.py` `require_token`.

```sh
curl -H "Authorization: Bearer $(cat ~/.modbus-bridge-token)" \
  http://127.0.0.1:8080/api/v1/devices/unit1/points
```

Writes, pause and setting changes log who made them (`api.py` `require_token`): `token N`, N being the token's line in `--token-file` counted from 1, never the token itself; with Security off, `no sign-in (<address>)`.

## Errors

Errors are FastAPI's `{"detail": "..."}` with a status code (`api.py`):

| Status | When |
|---|---|
| 401 | Security on, and no valid token |
| 403 | Security off and the request is not from a trusted network; writes off for the device; or a write, pause or setting change on a bridge started without `--settings` |
| 404 | No such device, user quirk or item |
| 409 | A state that does not allow it: user quirks off (no `--user-quirks`), restart while paused |
| 422 | A body or value that is refused: a value out of range, a wrong shape, a register range past 65535 |
| 502 | The device refused a raw register read |
| 503 | The device is not ready, refused or paused; or it gives no scale factor for a write |

A refused write never writes anything: the reason is in the answer and in the control log ([Writes](../guide/writes.md)).

## The event stream

`GET /api/v1/devices/{id}/events` is a server-sent event stream (`text/event-stream`, `api.py` `event_stream`). Each event has a name, an `id` (the device's sequence number) and JSON data:

| Event | When | Data |
|---|---|---|
| `snapshot` | First, on connect | `{"device", "sequence", "points": {key: point}, "commands", "last_command"}`, as `GET .../points` |
| `change` | A point's value or availability changed | One point |
| `removed` | A quirk took a point away | `{"key"}` |
| `device` | The same device came back with other firmware or options | `{"identity"}` |
| `command` | The Last Command changed (with `--settings`) | The Last Command payload ([MQTT](mqtt.md#last-command)) |

An idle stream sends a `: keep-alive` comment every 15 s (`KEEPALIVE`). The start of a real stream, from the bridge on the emulator:

```text
event: snapshot
id: 2
data: {"device": "unit1", "sequence": 2, "points": {"1.DA": {"key": "1.DA", "name": "DA", "label": "Device Address", "units": null, "writable": true, "type": "uint16", "value": 1, "available": true, "quirks": []}, ...
```

```sh
curl -N http://127.0.0.1:8080/api/v1/devices/unit1/events
```

## A point

Each point in `points`, `snapshot` and `change` (`api.py` `point_json`), from the emulator:

```json
{"key": "713.SoC", "name": "SoC", "label": "State of Charge", "units": "Pct", "writable": false,
 "type": "uint16", "value": 33.0, "available": true, "quirks": []}
```

`key` is `<model>.<point>`. A value the device did not give is `null` with `available: false`, never 0 (rule 8).
