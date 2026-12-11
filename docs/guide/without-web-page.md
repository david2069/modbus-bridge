# Without the web page

Part of the [install guide](../../INSTALL.md).

Everything the web page does can be done without a browser: the bridge is set up by command-line options, environment variables and files, and run through its REST API. This suits a server with no screen, a script, or a Home Assistant automation. The examples use `curl`, the Python route's paths ([route 2](../../INSTALL.md#2-python)) and the address `127.0.0.1:8080`; the device id is `unit1` unless you set `--device-id` or use `--devices`.

## 1. Set it up

Nothing is set up on the web page that cannot be set here.

| What | How |
|---|---|
| The device | `--device-host`, `--device-port`, `--unit`, `--device-id`, `--pics` ([route 2](../../INSTALL.md#run-the-bridge)) |
| Several devices | `--devices FILE`, a JSON file ([Devices](../../INSTALL.md#devices)) |
| Quirks | `--quirks DIR` (repeatable), `--quirk-off ID` (repeatable) |
| Your own quirks | `--user-quirks DIR`: also needed to switch a quirk off through the API (section 6) |
| Settings and the control log | `--settings DIR`: needed for **Allow writes**, pause, the control log and the Logs kept across a restart |
| Writes for every device at start | `--allow-writes` (needs `--settings`); a setting saved later (section 4) takes precedence |
| Home Assistant | `--mqtt` and the `--mqtt-…` options ([Home Assistant](home-assistant.md)) |
| Security | `--security on` and `--token-file FILE` ([Security](../../INSTALL.md#security)) |
| Where it listens | `--listen-host`, `--listen-port` |
| How much it logs | `--log-level debug`, `info` or `warning` |

Every option can also be an environment variable: its name in capitals, with `_` for `-` (`--device-host` is `DEVICE_HOST`), as in Docker Compose ([Settings from environment variables](../../INSTALL.md#settings-from-environment-variables)). `modbus-bridge run --help` lists them all.

For example, one device, writes possible, Home Assistant on, with everything kept in `~/.modbus-bridge-settings`:

```sh
PKG=$(~/modbus-bridge-venv/bin/python -c "import modbus_bridge, os; print(os.path.dirname(modbus_bridge.__file__))")
~/modbus-bridge-venv/bin/modbus-bridge run \
  --device-host 192.0.2.10 --pics "$PKG/pics_profiles/SM-000028.json" \
  --quirks "$PKG/quirk_sets" --settings ~/.modbus-bridge-settings \
  --mqtt --mqtt-host 192.0.2.20 --mqtt-username bridge --mqtt-password-file ~/.mqtt-password
```

The start log says what was set and from where: the variables used, Security, each device's quirks, whether writes are on and why, and the MQTT broker.

## 2. Check it is running

```sh
B=http://127.0.0.1:8080/api/v1
curl -s $B/health                 # {"status": "ok", "version": "…"}; never needs a token
curl -s $B/devices                # each device: ready, last_error, refused, paused
```

With Security on, add `-H "Authorization: Bearer $(cat ~/.modbus-bridge-token)"` to every call but `/health`. A device that is not ready shows `"ready": false` and why in `last_error`; it is tried again every 30 s.

## 3. Read the values (Dashboard, Explorer)

```sh
curl -s $B/devices/unit1/points                 # every point: value, units, available, quirks
curl -s $B/devices/unit1/points | python3 -m json.tool | less
curl -sN $B/devices/unit1/events                # a live stream of changes; Ctrl-C to stop
curl -s "$B/devices/unit1/registers?address=40000&count=4"   # registers as the device gives them
```

A point the bridge could not read is `"available": false` with the reason, never a 0 or a guess.

## 4. Allow writes, and write (Settings)

```sh
curl -s $B/devices/unit1/settings               # Allow writes now, its source, the writable points
curl -s -X PUT $B/devices/unit1/settings/allow_writes \
  -H 'Content-Type: application/json' -d '{"value": true, "reason": "testing"}'
curl -s -X POST "$B/devices/unit1/command?dry=1" \
  -H 'Content-Type: application/json' -d '{"slug": "704.WMaxLimPct", "value": 50}'   # check only
curl -s -X POST $B/devices/unit1/command \
  -H 'Content-Type: application/json' -d '{"slug": "704.WMaxLimPct", "value": 50}'
```

The answer says whether the device read the value back (`confirmed`). What is refused, and why, is in [Writes](writes.md). Turn writes off again with `{"value": false}`.

## 5. Pause, resume and restart the Modbus client (Settings)

Before another program connects to a device that takes one client:

```sh
curl -s -X POST $B/devices/unit1/modbus-client/pause \
  -H 'Content-Type: application/json' -d '{"minutes": 30, "reason": "vendor tool"}'
curl -s $B/devices/unit1/modbus-client          # the state
curl -s -X POST $B/devices/unit1/modbus-client/resume
curl -s -X POST $B/devices/unit1/modbus-client/restart
```

Without `/devices/unit1`, the same calls act on every device. More in [Pause, resume and restart](pause.md).

## 6. Quirks (Quirks)

```sh
curl -s $B/devices/unit1/quirks                 # each quirk: reason, source, on or off
curl -s -X PUT "$B/devices/unit1/quirks/fwh-n1-r2/off?reason=testing"     # switch one off
curl -s -X DELETE "$B/devices/unit1/quirks/fwh-n1-r2/off?reason=done"     # and back on
```

Switching a quirk off or on through the API needs `--user-quirks`: the change is kept there, with an audit entry; without it the call is refused. To keep a quirk off from the start, give `--quirk-off ID` instead. Your own quirks are files in the `--user-quirks` folder, one per device, and can be checked, saved and removed through `…/user-quirks` ([REST endpoint reference](../developers/api-endpoints.md)).

## 7. Home Assistant (Home Assistant, Settings → MQTT)

```sh
curl -s $B/mqtt                                 # the broker, the state, counts; never the password
curl -s $B/devices/unit1/ha-entities            # every entity Home Assistant is sent, and its state
```

The broker is set only by options at start (section 1). To run the publisher apart from the bridge, use `modbus-bridge mqtt` ([Home Assistant](home-assistant.md)).

## 8. Logs (Logs)

The log goes to the terminal (or `docker compose logs`). Through the API:

```sh
curl -s "$B/logs?limit=50"                      # the newest lines
curl -s "$B/logs/export?format=text&level=WARNING" -o bridge-log.txt
curl -s "$B/devices/unit1/control-log/export?format=csv" -o writes.csv
```

Exports mask serials and IP addresses.

## 9. What is kept where

| What | Where |
|---|---|
| Allow writes, pauses, the control log, the Logs' lines, the MQTT client id | The `--settings` folder: `settings.json`, `modbus-bridge.db`, `mqtt-client-id` |
| Your own quirks, quirks switched off through the API, and their audit | The `--user-quirks` folder |
| The token | The `--token-file` file |

Without `--settings`, nothing is saved, and Allow writes cannot be switched on ("the bridge was started without --settings DIR"), so every write is refused; pause, resume and restart are refused too. The full list is in [Where things are](../../INSTALL.md#where-things-are). Every path is also on the bridge's own API page, `http://127.0.0.1:8080/docs`.
