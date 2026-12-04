# Installing modbus-bridge

**State on 2026-12-04** (version 0.0.1; first written 2026-12-01). This is an early, read-only bridge for people comfortable with a terminal. It has been tested against the [FranklinWH gateway emulator](https://pypi.org/project/franklinwh-gateway-emulator/) only, never a real device. Things will change; check the date.

## 1. What it does today, and what it does not

**Works today:**

1. **Reads a SunSpec device over Modbus TCP.** It finds the SunSpec models, works out which points the device really implements, and polls them every 5 seconds.
2. **Applies quirks as data.** Corrections for a maker, model or firmware live in JSON files, each with its reason and source. Each quirk can be switched off. The FranklinWH aGate set ships with the bridge.
3. **Has a REST API** with a token: devices, points, where each point is read, quirks, a change stream, and a raw register read on request.
4. **Has a web page** at `/ui`: points by SunSpec model, with address, type, PICS status, certified value and range; a simple and a full view; quirks; the audit log; and a Settings tab with the "Allow writes" switch and the Modbus client's pause, resume and restart.
5. **Feeds Home Assistant through MQTT Discovery**, inside the bridge with `--mqtt` or as a separate program: entities appear by themselves and go unavailable when the bridge stops. It can log in to the broker and use TLS, and it sends every entity again when Home Assistant restarts.
6. **User quirks** (your own corrections) can be added, checked, previewed and switched off through the API, with an audit log.
7. **Writes a short list of points through the API**, off until you allow them (section 8a): today the active power limit (`704.WMaxLimPct`) and its enable. Every write is checked, read back and logged.
8. **Pauses its Modbus connection** for a time or until resumed, so another client can use the device, and restarts it (section 8b). The pause survives a restart of the bridge.

**Does not do today:**

1. **Few writes, and none from Home Assistant.** Only the points on the write list (section 8a), through the API. No modes, no charge or discharge; Home Assistant controls come later (queue step Q6b).
2. **Devices are set at start.** Several devices are listed in a file (section 4); to add or change one, edit the file and restart the bridge. A device that cannot be reached at start is tried again every 30 s while the others are served.
3. **The quirks are off unless you name them** with `--quirks`, as in section 4.
4. **No Home Assistant add-on yet**, so on HAOS the publisher's automatic broker setup is not usable today; give the broker and a login by hand (section 6).
5. **Little editing in the web page.** Its settings are "Allow writes" and the Modbus client's pause, resume and restart; user quirks are added through the API only.
6. **No published image and no systemd service.** Docker builds the image on your computer (section 9); without Docker the bridge runs in a terminal and stops when you close it.
7. **The PICS profile is not checked against your device.** Load `SM-000028.json` only for a FranklinWH aGate.
8. **No scheduler, tariffs, alerts or multi-device views,** and no pause from Home Assistant or on a schedule yet (issue #1). They are planned (phase P5 in [docs/design.md](docs/design.md)).
9. **The API is plain HTTP.** Keep it on `127.0.0.1` (the default), or on a network you trust.

## 2. What you need

1. **Python 3.12 or newer.**
2. **A Modbus TCP device that speaks SunSpec**, with its address, port (usually 502) and unit id (usually 1).
3. **Only one Modbus client at a time.** Many devices, the FranklinWH aGate among them, handle one client badly. Stop any other integration that reads the same device first.
4. For Home Assistant: an **MQTT broker**, such as Home Assistant's Mosquitto add-on, with MQTT set up in Home Assistant, and a broker user for the bridge.

## 3. Install

```sh
python3.12 -m venv ~/modbus-bridge-venv
~/modbus-bridge-venv/bin/pip install "git+https://github.com/david2069/modbus-bridge.git"
```

Make an API token. Every API call and the web page need it. It is read from a file, so it does not show in the process list:

```sh
~/modbus-bridge-venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))" > ~/.modbus-bridge-token
chmod 600 ~/.modbus-bridge-token
```

## 4. Run the bridge

The quirk sets and the PICS profile are installed with the package. This finds them:

```sh
PKG=$(~/modbus-bridge-venv/bin/python -c "import modbus_bridge, os; print(os.path.dirname(modbus_bridge.__file__))")
```

Start the bridge. Replace `192.0.2.10` with your device's address:

```sh
~/modbus-bridge-venv/bin/modbus-bridge run \
  --device-host 192.0.2.10 --device-port 502 --unit 1 \
  --token-file ~/.modbus-bridge-token \
  --quirks "$PKG/quirk_sets"
```

For a **FranklinWH aGate**, also add `--pics "$PKG/pics_profiles/SM-000028.json"`. It is the aGate's published SunSpec certificate: it says which points are implemented and gives the certified values and ranges.

Other options:

| Option | Default | What it does |
|---|---|---|
| `--interval` | 5 | Seconds between polls |
| `--listen-host`, `--listen-port` | 127.0.0.1, 8080 | Where the API and web page listen |
| `--device-id` | `unit1` | The device's name in API paths |
| `--quirk-off ID` | none | Switch off one quirk (repeatable) |
| `--user-quirks DIR` | off | Keep your own quirks in this folder |
| `--mqtt` | off | Also publish to Home Assistant, in the same program (section 6) |

**Several devices.** List them in a JSON file and give `--devices FILE` in place of `--device-host`, `--device-port`, `--unit`, `--device-id` and `--pics`:

```json
{"devices": [
  {"id": "agate", "host": "192.0.2.10", "port": 502, "unit": 1,
   "pics": "/path/to/SM-000028.json"},
  {"id": "inverter", "host": "192.0.2.11"}
]}
```

Each device needs an `id` (letters, digits, `_` and `-`) and a `host`; `port` is 502 and `unit` 1 unless given; `pics` and `quirk_off` (a list of quirk ids) are optional, and a relative `pics` path is read from the file's folder. `--quirks`, `--quirk-off`, `--interval` and `--timeout` apply to every device. Each device gets its own quirks for its own firmware, its own API paths and, with `--mqtt`, its own Home Assistant device. Devices at the same address (several units behind one gateway) share one Modbus connection, one request at a time. The bridge refuses to start if two devices report the same serial, as Home Assistant would merge them into one.

**A device that is down at start.** The bridge starts anyway and serves the devices it can read. The log names the one it cannot read, and the API shows it with `"ready": false` and `last_error`. It is tried again every 30 s for as long as the bridge runs, and served as soon as it answers; with `--mqtt` it then appears in Home Assistant. If it turns out to report the same serial as a device already served, it is refused on its own (the API's `refused` says why) and the others carry on. This applies to a single device too: the bridge keeps running and waits for it.

`modbus-bridge run --help` lists every option, and `modbus-bridge version` shows the installed version. The older form `python -m modbus_bridge.serve` still works.

On start, the bridge reads every model three times to see which points the device implements. That took a few seconds on the emulator; a real device may be slower. Stop it with Ctrl-C.

## 5. The web page

Open <http://127.0.0.1:8080/ui> and paste the token from `~/.modbus-bridge-token`.

The device, with its points grouped by SunSpec model. This is the full view: address, type, PICS status, certified value and range for each point:

![Full view of model 702](docs/images/install/ui-full-702.png)

The simple view shows only the points Home Assistant enables by default:

![Simple view](docs/images/install/ui-simple.png)

The Quirks tab lists every quirk with its reason and source, and whether it applies to this device:

![Quirks tab](docs/images/install/ui-quirks.png)

## 6. Home Assistant (MQTT)

The simplest way is to add `--mqtt` and the broker to the bridge's start command from section 4. Replace `192.0.2.20` with your broker's address:

```sh
~/modbus-bridge-venv/bin/modbus-bridge run \
  --device-host 192.0.2.10 --device-port 502 --unit 1 \
  --token-file ~/.modbus-bridge-token \
  --quirks "$PKG/quirk_sets" \
  --mqtt --mqtt-host 192.0.2.20 --mqtt-port 1883 \
  --mqtt-username modbus-bridge --mqtt-password-file ~/.modbus-bridge-mqtt-password
```

The publisher then starts once the API is up, and on Ctrl-C it marks the device unavailable before the bridge stops. If the publisher stops with an error, the whole bridge stops, so you are never left with a bridge that quietly no longer feeds Home Assistant. The broker options without `--mqtt` are refused.

Or run the publisher as a separate program, for example on another computer, while the bridge runs:

```sh
~/modbus-bridge-venv/bin/modbus-bridge mqtt \
  --api-url http://127.0.0.1:8080 --token-file ~/.modbus-bridge-token \
  --device-id unit1 --mqtt-host 192.0.2.20 --mqtt-port 1883 \
  --mqtt-username modbus-bridge --mqtt-password-file ~/.modbus-bridge-mqtt-password
```

Use one or the other, not both, for the same device. The separate publisher takes `--device-id` more than once for several devices.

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

## 7. Try it without a device

The FranklinWH gateway emulator behaves like an aGate on your own computer:

```sh
python3.12 -m venv ~/emulator-venv
~/emulator-venv/bin/pip install franklinwh-gateway-emulator==0.3.3
~/emulator-venv/bin/franklinwh-emulator serve --host 127.0.0.1 --port 5502 --setup in-service --no-control
```

Then start the bridge as in section 4, with `--device-host 127.0.0.1 --device-port 5502` and the aGate PICS profile. If a port is in use, pick another; the emulator's own fleet page uses 5020–5119.

## 8. The API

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

## 8a. Writes

Writes are off for every device until you allow them. They need a folder for settings and the control log:

```sh
modbus-bridge run --device-host 192.0.2.10 --token-file ~/.modbus-bridge-token \
  --quirks src/modbus_bridge/quirk_sets --settings ~/.modbus-bridge-settings
```

1. **Allow writes:** on the web page, open the device's **Settings** tab and tick **Allow writes**; you can give a reason. Saved there, it takes precedence over `--allow-writes`, which only sets the start value for every device. The start log says, per device, whether writes are on and why.
2. **Write:** `POST /api/v1/devices/{id}/command` with `{"slug": "704.WMaxLimPct", "value": 50}`. Add `?dry=1` to check without writing. The answer says whether the device reads back the new value (`confirmed`).
3. **What is refused, with nothing written:** writes off (403); a point not on the list (400); a value outside its range, not a whole step of the device's scale, or an enum name it does not know (422). Values are never clamped or rounded.
4. **The control log** (`control-<id>.jsonl` in the settings folder) has a line for every write, refusal and change of the switch: when, which token, the value before, asked and after.
5. **FranklinWH aGate:** writes are sent at SunSpec base 0 (quirk `fwh-w-base0`): the aGate answers a write at 40000+ with the wrong address. On the emulator, as on the aGate it copies, a write of `704.WMaxLimPctEna` is accepted but not kept, so the answer says `confirmed: false`.

## 8b. Pause, resume and restart the Modbus client

A Modbus device such as the FranklinWH aGate may take only one client. Before another program connects to it, pause the bridge's connection instead of stopping the bridge. This also needs `--settings DIR`, because the pause is saved there and every action is logged.

1. **Pause:** on the device's **Settings** tab, **Pause for 15 min**, **30 min**, **1 h**, or **Pause until** a time, with an optional reason. Or `POST /api/v1/devices/{id}/modbus-client/pause` with `{"minutes": 30, "reason": "…"}`, or `{"until": "2026-12-04T21:00:00+11:00", "reason": "…"}`. `{"until": null}` pauses until you resume it.
2. **While paused:**
   - the connection is closed, and nothing is read or written;
   - the points show as unavailable in the API and in Home Assistant, with "paused until … (reason)";
   - writes are refused (503).
   - Devices at the same address and port (units behind one gateway) pause with it, and the answer names them.
3. **Resume:** by itself at the time, within one poll, or with **Resume now** (`…/modbus-client/resume`). The device is checked again before its values are trusted: if another device answers at the address, it is refused.
4. **Restart:** **Restart** (`…/modbus-client/restart`) closes the connection and checks the device again at once. It is refused (409) while paused, so a pause never ends by accident.
5. **The whole bridge:** the same under `/api/v1/modbus-client` acts on every device; `GET /api/v1/modbus-client` says the state of each.
6. **After a restart of the bridge** a pause still holds: the bridge does not connect to that device until the time. Each pause, resume and restart is a line in the control log (`control-<id>.jsonl`), with the token and reason.

## 9. Docker

The repository has a `Dockerfile` and a `docker-compose.yml` that runs the bridge with MQTT and a Mosquitto broker. Both restart by themselves. The image is built on your computer; none is published yet. It was tested with Podman, which runs the same files; with Docker, use `docker compose` as below.

1. Get the files and make the data folders:

   ```sh
   git clone https://github.com/david2069/modbus-bridge.git
   cd modbus-bridge
   mkdir -p data/bridge data/mosquitto
   ```

2. Put the API token and a broker password in `data/bridge`. The `data` folder is never committed:

   ```sh
   python3 -c "import secrets; print(secrets.token_urlsafe(32))" > data/bridge/token
   printf '%s\n' 'the-broker-password' > data/bridge/mqtt-password
   chmod 600 data/bridge/*
   ```

3. Make the broker user. The broker refuses anyone without a login:

   ```sh
   docker compose run --rm mosquitto mosquitto_passwd -c -b /mosquitto/data/passwd modbus-bridge "$(cat data/bridge/mqtt-password)"
   ```

4. The bridge runs as user 10001, not as root. On Linux, let it read its folder:

   ```sh
   sudo chown -R 10001:10001 data/bridge
   ```

5. In `docker-compose.yml`, replace `192.0.2.10` with your device's address. For a FranklinWH aGate, add `--pics=/app/pics_profiles/SM-000028.json` to the `command` list. The shipped quirk sets are at `/app/quirk_sets`.

6. Start it:

   ```sh
   docker compose up -d --build
   docker compose logs -f modbus-bridge
   ```

The API and web page are at <http://127.0.0.1:8080/ui>, on this computer only. In Home Assistant, add the MQTT integration with this computer's address, port 1883, user `modbus-bridge` and the broker password. If Home Assistant already has a broker, remove the `mosquitto` service and point `--mqtt-host` at that broker instead.

The health check only asks the bridge's API whether it is up; it never reads the device, so a slow or lost device does not restart the container. Its values show as unavailable until the device answers again. `docker compose stop` marks the device unavailable in Home Assistant before the bridge stops.

