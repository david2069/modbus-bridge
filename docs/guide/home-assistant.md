# Home Assistant (MQTT)

Part of the [install guide](../../INSTALL.md).

The simplest way is to add `--mqtt` and the broker to the bridge's start command from [route 2 of the install guide](../../INSTALL.md#2-python). Replace `192.0.2.20` with your broker's address:

```sh
~/modbus-bridge-venv/bin/modbus-bridge run \
  --device-host 192.0.2.10 --device-port 502 --unit 1 \
  --quirks "$PKG/quirk_sets" \
  --mqtt --mqtt-host 192.0.2.20 --mqtt-port 1883 \
  --mqtt-username modbus-bridge --mqtt-password-file ~/.modbus-bridge-mqtt-password
```

The publisher then starts once the API is up, and on Ctrl-C it marks the device unavailable before the bridge stops. If the publisher stops with an error, the whole bridge stops, so you are never left with a bridge that quietly no longer feeds Home Assistant. The broker options without `--mqtt` are refused.

Or run the publisher as a separate program, for example on another computer, while the bridge runs:

```sh
~/modbus-bridge-venv/bin/modbus-bridge mqtt \
  --api-url http://127.0.0.1:8080 \
  --device-id unit1 --mqtt-host 192.0.2.20 --mqtt-port 1883 \
  --mqtt-username modbus-bridge --mqtt-password-file ~/.modbus-bridge-mqtt-password
```

With the bridge's Security on, also give the separate publisher `--token-file ~/.modbus-bridge-token` ([Security](../../INSTALL.md#security)). Use one or the other, not both, for the same device. The separate publisher takes `--device-id` more than once for several devices.

The broker password is read from a file, so it does not show in the process list. Put it on the first line and keep it private:

```sh
printf '%s\n' 'the-broker-password' > ~/.modbus-bridge-mqtt-password
chmod 600 ~/.modbus-bridge-mqtt-password
```

For the Mosquitto add-on, make the user under **Settings → People → Users** (Mosquitto accepts Home Assistant users), or in the add-on's `logins` option. Leave out both login options for a broker that allows anonymous connections.

| Option | What it does |
|---|---|
| `--mqtt-username`, `--mqtt-password-file` | Log in to the broker; give both or neither |
| `--mqtt-tls` | Use TLS, checked against your computer's trusted certificates; the port becomes 8883 unless you give `--mqtt-port` |
| `--mqtt-ca-file PATH` | Use TLS, checked against this certificate authority (for a broker with its own certificate) |
| `--mqtt-prefix` (with `run --mqtt`), `--prefix` (with `mqtt`) | The MQTT topic prefix; default `modbus_bridge` |

**Two bridges on one broker:** give each its own `--mqtt-prefix` (for example `modbus_bridge_shed`). Each bridge already connects with its own MQTT client id (`<prefix>_bridge_` and 8 random characters, kept in the `--settings` folder as `mqtt-client-id`, or new at each start without it), so they no longer knock each other off the broker. With the same prefix they would still write to the same Home Assistant "Bridge problem" and "Bridge heartbeat" entities.

The broker's certificate and name are always checked; there is no way to turn the check off. Left out `--mqtt-host`, the publisher asks the Home Assistant Supervisor for the broker; that only works inside the Home Assistant add-on, which comes with release 0.2.0 ([route 3](../../INSTALL.md#3-home-assistant-add-on)).

The device appears in Home Assistant under **Settings → Devices & services → MQTT**. Measurements (inverter, battery, meter) are enabled; settings and curves are created but disabled, and can be enabled one by one. When the publisher stops, the entities show as unavailable.

## Last Command and Last Command Result

For a device with a control log (the bridge started with `--settings`, [Writes](writes.md)), Home Assistant also gets two sensors on that device, as the Direct Connect bridge has:

| Entity | What it shows |
|---|---|
| **Last Command** | The last write sent to the device, for example `704.WMaxLimPct → 70`. Attributes: when, and where it came from (`api`) |
| **Last Command Result** | What came of it, for example `Confirmed: 704.WMaxLimPct → 70`. Attributes: `result` (one of `sent`, `accepted`, `confirmed`, `refused`, `failed`, for automations), `detail` (the full reason) and when |

`accepted` means the device took the write but reads back another value, or could not be read back. Changing **Allow writes** and pausing the Modbus client are not commands. Both sensors come from the control log, so after a restart they show the last command again, and they stay readable while the device is down.

## The bridge's own device

Beside each Modbus device, Home Assistant gets one device for the bridge itself, **Modbus Connection Bridge**, with two diagnostic entities, as FranklinWH Modbus Bridge and Direct Connect have:

| Entity | What it shows |
|---|---|
| **Bridge heartbeat** | The time of the bridge's last sign of life, sent every minute, but only after the bridge's API has answered. A bridge that has stopped or hung shows an old time |
| **Bridge problem** | On while any device is unreachable, refused or failing; its attributes list each device's state and why. A device you paused is listed, not a problem |

Neither goes unavailable when a device or the bridge is down, so both can still be read then. A separate publisher (`modbus-bridge mqtt`) publishes them too; for a second one against the same bridge, add `--no-bridge-device`.

To be told when the bridge stops, add an automation in Home Assistant (the entity id may differ; check it under the Modbus Connection Bridge device. Installs from before the rename keep `sensor.modbus_bridge_bridge_heartbeat`, as Home Assistant keeps entity ids):

```yaml
alias: Modbus Connection Bridge stopped
triggers:
  - trigger: template
    value_template: >
      {{ now() - as_datetime(states('sensor.modbus_connection_bridge_bridge_heartbeat'), now())
         > timedelta(minutes=5) }}
actions:
  - action: persistent_notification.create
    data:
      message: "Modbus Connection Bridge has sent no heartbeat for 5 minutes."
```

Home Assistant shows values with a suggested number of decimals for each unit (for example one for %, none for W, two for kWh). Your own setting for an entity in Home Assistant wins.
