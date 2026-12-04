# Installing modbus-bridge

**State on 2026-12-05** (version 0.0.1; first written 2026-12-01). This is an early bridge for people comfortable with a terminal. It has been tested against the [FranklinWH gateway emulator](https://pypi.org/project/franklinwh-gateway-emulator/) only, never a real device. Things will change; check the date.

Two ways to run it. Pick one:

| Route | Best for | Home Assistant (MQTT) | Section |
|---|---|---|---|
| **Docker Compose** | Running it all the time, with its own Mosquitto broker | Set up in `docker-compose.yml` | [1. Docker Compose](#1-docker-compose) |
| **Python** | Trying it, or running it in a terminal | `--mqtt` and the broker options | [2. Python](#2-python) |

There is no Home Assistant add-on yet.

> **Unofficial software.** modbus-bridge is not made, endorsed or supported by FranklinWH or by any other maker of the devices it reads. Their names are used only to say what it talks to. It is provided as is, under the MIT licence, with no warranty.
>
> It can write to grid-connected equipment. Writes are off until you allow them, and only a short list of points can be written ([Writes](docs/guide/writes.md)).
>
> Report problems here, not to the device's maker: <https://github.com/david2069/modbus-bridge/issues>

## What it does today, and what it does not

**Works today:**

1. **Reads a SunSpec device over Modbus TCP.** It finds the SunSpec models, works out which points the device really implements, and polls them every 5 seconds.
2. **Applies quirks as data.** Corrections for a maker, model or firmware live in JSON files, each with its reason and source. Each quirk can be switched off. The FranklinWH aGate set ships with the bridge.
3. **Has a REST API** with a token: devices, points, where each point is read, quirks, a change stream, and a raw register read on request.
4. **Has a web page** at `/ui`: points by SunSpec model, with address, type, PICS status, certified value and range; a simple and a full view; quirks; the audit log; and a Settings tab with the "Allow writes" switch and the Modbus client's pause, resume and restart.
5. **Feeds Home Assistant through MQTT Discovery**, inside the bridge with `--mqtt` or as a separate program: entities appear by themselves and go unavailable when the bridge stops. It can log in to the broker and use TLS, and it sends every entity again when Home Assistant restarts.
6. **User quirks** (your own corrections) can be added, checked, previewed and switched off through the API, with an audit log.
7. **Writes a short list of points through the API**, off until you allow them ([Writes](docs/guide/writes.md)): today the active power limit (`704.WMaxLimPct`) and its enable. Every write is checked, read back and logged.
8. **Pauses its Modbus connection** for a time or until resumed, so another client can use the device, and restarts it ([Pause](docs/guide/pause.md)). The pause survives a restart of the bridge.

**Does not do today:**

1. **Few writes, and none from Home Assistant.** Only the points on the write list ([Writes](docs/guide/writes.md)), through the API. No modes, no charge or discharge; Home Assistant controls come later (queue step Q6b).
2. **Devices are set at start.** Several devices are listed in a file ([Devices](#devices)); to add or change one, edit the file and restart the bridge. A device that cannot be reached at start is tried again every 30 s while the others are served.
3. **The quirks are off unless you name them** with `--quirks`, as in [route 2](#2-python).
4. **No Home Assistant add-on yet**, so on HAOS the publisher's automatic broker setup is not usable today; give the broker and a login by hand ([Home Assistant](docs/guide/home-assistant.md)).
5. **Little editing in the web page.** Its settings are "Allow writes" and the Modbus client's pause, resume and restart; user quirks are added through the API only.
6. **No published image and no systemd service.** Docker builds the image on your computer ([route 1](#1-docker-compose)); without Docker the bridge runs in a terminal and stops when you close it.
7. **The PICS profile is not checked against your device.** Load `SM-000028.json` only for a FranklinWH aGate.
8. **No scheduler, tariffs, alerts or multi-device views,** and no pause from Home Assistant or on a schedule yet (issue #1). They are planned (phase P5 in [docs/design.md](docs/design.md)).
9. **The API is plain HTTP.** Keep it on `127.0.0.1` (the default), or on a network you trust.

## Prerequisites

1. **Python 3.12 or newer.**
2. **A Modbus TCP device that speaks SunSpec**, with its address, port (usually 502) and unit id (usually 1).
3. **Only one Modbus client at a time.** Many devices, the FranklinWH aGate among them, handle one client badly. Stop any other integration that reads the same device first.
4. For Home Assistant: an **MQTT broker**, such as Home Assistant's Mosquitto add-on, with MQTT set up in Home Assistant, and a broker user for the bridge.

## 1. Docker Compose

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

## 2. Python

```sh
python3.12 -m venv ~/modbus-bridge-venv
~/modbus-bridge-venv/bin/pip install "git+https://github.com/david2069/modbus-bridge.git"
```

Make an API token. Every API call and the web page need it. It is read from a file, so it does not show in the process list:

```sh
~/modbus-bridge-venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))" > ~/.modbus-bridge-token
chmod 600 ~/.modbus-bridge-token
```

### Run the bridge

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
| `--mqtt` | off | Also publish to Home Assistant, in the same program ([Home Assistant](docs/guide/home-assistant.md)) |

`modbus-bridge run --help` lists every option, and `modbus-bridge version` shows the installed version. The older form `python -m modbus_bridge.serve` still works.

On start, the bridge reads every model three times to see which points the device implements. That took a few seconds on the emulator; a real device may be slower. Stop it with Ctrl-C.

## Devices

These work the same in both routes. In Docker Compose, put the options in the `command` list.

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

## Try it without a device

The FranklinWH gateway emulator behaves like an aGate on your own computer:

```sh
python3.12 -m venv ~/emulator-venv
~/emulator-venv/bin/pip install franklinwh-gateway-emulator==0.3.3
~/emulator-venv/bin/franklinwh-emulator serve --host 127.0.0.1 --port 5502 --setup in-service --no-control
```

Then start the bridge as in [route 2](#2-python), with `--device-host 127.0.0.1 --device-port 5502` and the aGate PICS profile. If a port is in use, pick another; the emulator's own fleet page uses 5020–5119.

## Next steps

1. [The web page](docs/guide/web-page.md): the points, the quirks, the audit log and the settings.
2. [Home Assistant](docs/guide/home-assistant.md): publish the device through MQTT.
3. [The API](docs/guide/api.md): the REST paths and the token.
4. [Writes](docs/guide/writes.md): allow writes and write a point.
5. [Pause, resume and restart](docs/guide/pause.md): free the device for another Modbus client.

## Upgrading

- **Docker Compose:** `git pull`, then `docker compose up -d --build`.
- **Python:** stop the bridge (Ctrl-C), then:

  ```sh
  ~/modbus-bridge-venv/bin/pip install --upgrade --force-reinstall "git+https://github.com/david2069/modbus-bridge.git"
  ```

  `--force-reinstall` is needed because `main` keeps the version number 0.0.1. Then start the bridge again.
- **What is kept:** the token file, the settings folder (`--settings`, with the "Allow writes" switches, pauses and control logs) and the user-quirks folder (`--user-quirks`). They are plain files outside the package; nothing has to be migrated.

## Uninstalling

1. Stop the bridge: Ctrl-C, or `docker compose down`. With MQTT, the device is marked unavailable in Home Assistant as it stops.
2. **The Home Assistant entities stay until you remove them.** The bridge has no "unpublish" command yet. Its discovery messages are kept (retained) on the broker, so Home Assistant brings the device back after a restart unless they are removed:
   - with an MQTT client, publish an empty retained message to each topic under `homeassistant/sensor/` whose name starts with `modbus_bridge_`, and clear the topics under `modbus_bridge/` (these are the default names; with `--mqtt-prefix`, use yours);
   - then delete the device in Home Assistant under **Settings → Devices & services → MQTT**.
3. **Python:** delete the venv (`~/modbus-bridge-venv`). **Docker Compose:** `docker compose down -v`, then delete the folder, and the image `modbus-bridge:local` if you like.
4. Delete the token file, and the settings and user-quirks folders if you made them. The control logs are in the settings folder; keep a copy if you need the record.

## Troubleshooting

**A device shows unavailable, or `"ready": false`.** `/api/v1/devices` gives `last_error`. Check the address, port and unit, and that no other Modbus client is connected to the device: many devices, the aGate among them, take one client at a time. A device that cannot be read is tried again every 30 s ([Devices](#devices)).

**A device shows "paused until …".** Its Modbus connection was paused on purpose ([Pause](docs/guide/pause.md)). Resume it on the device's **Settings** tab, or wait for the time.

**No entities in Home Assistant.** Check that the bridge was started with `--mqtt` (or that the separate publisher runs), that its log has no broker error, and that Home Assistant's MQTT integration uses the same broker. A device that is not ready yet is published once it is; the log says "Device … is not ready".

**Writes or pause are refused with 403.** Both need the bridge started with `--settings DIR`, and writes need **Allow writes** on the device's **Settings** tab. The Docker Compose file does not have `--settings` yet; add `- --settings=/data/settings` to the `command` list.

**The web page asks for the token again.** It keeps the token for the browser tab only. Paste it again from the token file.

**"Address already in use" at start.** Another program has the port. Pick another with `--listen-port`.

## Where things are

| | |
|---|---|
| Web page | `http://127.0.0.1:8080/ui` (`--listen-host`, `--listen-port`) |
| REST API | `/api/v1/…`; the full list at `/docs` while the bridge runs ([The API](docs/guide/api.md)) |
| API token | `~/.modbus-bridge-token` (`--token-file`); `data/bridge/token` in Docker Compose |
| Settings and control logs | The folder given with `--settings`: `settings.json` and `control-<id>.jsonl` |
| Your own quirks | The folder given with `--user-quirks` |
| Shipped quirk sets and PICS profiles | In the package: `$PKG/quirk_sets` and `$PKG/pics_profiles` ([route 2](#2-python)); `/app/quirk_sets` and `/app/pics_profiles` in Docker |
| Logs | The terminal the bridge runs in; `docker compose logs modbus-bridge` in Docker Compose |
| Docker Compose data | `data/bridge` (token, broker password) and `data/mosquitto` |
