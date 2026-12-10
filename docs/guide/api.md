# The API

Part of the [install guide](../../INSTALL.md).

All paths start with `/api/v1`. With Security off (the default), they answer from a trusted network without a token. With Security on, they need the header `Authorization: Bearer <token>`, except `/api/v1/health` ([Security](../../INSTALL.md#security)). For example:

```sh
curl http://127.0.0.1:8080/api/v1/devices/unit1/points
# with Security on:
curl -H "Authorization: Bearer $(cat ~/.modbus-bridge-token)" http://127.0.0.1:8080/api/v1/devices/unit1/points
```

| Path | What it gives |
|---|---|
| `/devices` and `/devices/{id}` | The device, its identity and its SunSpec models |
| `/devices/{id}/points` | Every point's value, units and quirks |
| `/devices/{id}/point-info` | Where each point is read, and what the PICS says about it |
| `/devices/{id}/quirks` | The quirks, with their reasons and sources |
| `/devices/{id}/registers?address=N&count=C` | Registers exactly as the device gives them, with no quirk |
| `/devices/{id}/events` | A stream of changes (server-sent events) |
| `/devices/{id}/user-quirks` | Your own quirks, and their audit log |
| `/devices/{id}/control-log` | Every write, refusal and change of "Allow writes" (needs `--settings`) |
| `/devices/{id}/ha-entities` | Every entity Home Assistant is sent for the device: ids, topics, classes, unit, decimals, enabled by default, state now |
| `/mqtt` | The MQTT publisher run in this bridge (`--mqtt`): broker, prefixes and each device's state and counts; never the password |
| `/logs` | The bridge's recent log lines, oldest first: the latest 2,000; with `--settings` also those from before a restart (#56) |
| `/logs/export?format=text\|json` | Every line kept (with `--settings`, every saved one), filtered by `level`, `source`, `device`, `search`, with serials and IP addresses masked |

The full list is at <http://127.0.0.1:8080/docs> while the bridge runs, and in the [REST endpoint reference](../developers/api-endpoints.md).
