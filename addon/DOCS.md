# Modbus Connection Bridge

Reads a Modbus TCP device (SunSpec models and raw register maps) and publishes it to Home Assistant over MQTT. Unofficial; not affiliated with any maker.

## Setup

1. Install the **Mosquitto broker** add-on, if you have no broker yet. The bridge takes the broker from the Supervisor; there is nothing to type.
2. On the **Configuration** tab, set **device_host** to your device's address (for example `192.0.2.10`), and **device_port** and **unit** if they differ from 502 and 1.
3. For a FranklinWH aGate, set **pics** to `SM-000028`, the shipped profile. Another profile: give its path.
4. Start the add-on and open **Modbus ConBridge** in the sidebar.

## Options

| Option | Default | What it does |
|---|---|---|
| `device_host` | (none) | The device's address. Needed. |
| `device_port` | 502 | The device's Modbus TCP port. |
| `unit` | 1 | The Modbus unit id. |
| `pics` | (none) | A PICS profile: a shipped one by name (`SM-000028`), or a path. |
| `interval` | 5 | Seconds between polls. |
| `mqtt` | true | Publish to Home Assistant through the Supervisor's broker. |
| `allow_writes` | false | Allow writes to the device. A setting saved on the web page takes precedence. |
| `log_level` | info | `debug`, `info` or `warning`. |

Settings saved on the web page, the control log of writes and the Logs tab's lines are kept in the add-on's `/data`.

## Security

The add-on runs with Security off: the sidebar panel needs no sign-in, because Home Assistant's proxy is on a trusted network. Port 8080 is closed by default. **If you open it, anyone on a private network who can reach Home Assistant can use the bridge without signing in**, writes included where they are allowed.

## One client per device

Many Modbus devices take only one client at a time. Don't run this add-on and another Modbus client (another bridge, an integration) against the same device.
