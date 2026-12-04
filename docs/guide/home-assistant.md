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

The broker's certificate and name are always checked; there is no way to turn the check off. Left out `--mqtt-host`, the publisher asks the Home Assistant Supervisor for the broker; that only works inside a HAOS add-on, which does not exist yet.

The device appears in Home Assistant under **Settings → Devices & services → MQTT**. Measurements (inverter, battery, meter) are enabled; settings and curves are created but disabled, and can be enabled one by one. When the publisher stops, the entities show as unavailable.
