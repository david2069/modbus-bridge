# The API

Part of the [install guide](../../INSTALL.md).

All paths start with `/api/v1` and need the header `Authorization: Bearer <token>`, except `/api/v1/health`. For example:

```sh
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

The full list is at <http://127.0.0.1:8080/docs> while the bridge runs.
