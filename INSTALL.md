# Installing Modbus Connection Bridge

**State on 2026-12-12** (release 0.3.0; first written 2026-12-01). This is an early bridge for people comfortable with a terminal. It has been tested against the [FranklinWH gateway emulator](https://pypi.org/project/franklinwh-gateway-emulator/) only, never a real device. Things will change; check the date.

Three ways to run it. Pick one:

| Route | Best for | Home Assistant (MQTT) | Section |
|---|---|---|---|
| **Docker Compose** | Running it all the time, with its own Mosquitto broker | Set up in `docker-compose.yml` | [1. Docker Compose](#1-docker-compose) |
| **Python** | Trying it, or running it in a terminal | `--mqtt` and the broker options | [2. Python](#2-python) |
| **Home Assistant add-on** (from release 0.2.0) | Home Assistant OS or Supervised | Nothing to set: the Supervisor's broker | [3. Home Assistant add-on](#3-home-assistant-add-on) |

> **Unofficial software.** Modbus Connection Bridge (`modbus-bridge`) is not made, endorsed or supported by FranklinWH or by any other maker of the devices it reads. Their names are used only to say what it talks to. It is provided as is, under the MIT licence, with no warranty.
>
> It can write to grid-connected equipment. Writes are off until you allow them, and only a short list of points can be written ([Writes](docs/guide/writes.md)).
>
> Report problems here, not to the device's maker: <https://github.com/david2069/modbus-bridge/issues>

## What it does today, and what it does not

**Works today:**

1. **Reads a SunSpec device over Modbus TCP.** It finds the SunSpec models, works out which points the device really implements, and polls them every 5 seconds.
2. **Applies quirks as data.** Corrections for a maker, model or firmware live in JSON files, each with its reason and source. Each quirk can be switched off. The FranklinWH aGate set ships with the bridge.
3. **Has a REST API,** open on your own networks or with a token ([Security](#security)): devices, points, where each point is read, quirks, a change stream, and a raw register read on request.
4. **Has a web page** at `/ui`: points by SunSpec model, with address, type, PICS status, certified value and range; a simple and a full view; quirks; a Logs tab (App log, Modbus, Integrations, Writes and Audit); and a Settings tab with the "Allow writes" switch and the Modbus client's pause, resume and restart.
5. **Feeds Home Assistant through MQTT Discovery**, inside the bridge with `--mqtt` or as a separate program: entities appear by themselves and go unavailable when the bridge stops. It can log in to the broker and use TLS, and it sends every entity again when Home Assistant restarts.
6. **User quirks** (your own corrections) can be added, checked, previewed and switched off through the API, with an audit log.
7. **Writes a short list of points through the API**, off until you allow them ([Writes](docs/guide/writes.md)): today the active power limit (`704.WMaxLimPct`) and its enable. Every write is checked, read back and logged.
8. **Pauses its Modbus connection** for a time or until resumed, so another client can use the device, and restarts it ([Pause](docs/guide/pause.md)). The pause survives a restart of the bridge.

**Does not do today:**

1. **Few writes, and none from Home Assistant.** Only the points on the write list ([Writes](docs/guide/writes.md)), through the API. No modes, no charge or discharge; Home Assistant controls come later (queue step Q6b).
2. **Devices are set at start.** Several devices are listed in a file ([Devices](#devices)); to add or change one, edit the file and restart the bridge. A device that cannot be reached at start is tried again every 30 s while the others are served.
3. **The quirks are off unless you name them** with `--quirks`, as in [route 2](#2-python).
4. **The Home Assistant add-on needs release 0.2.0 or later** ([route 3](#3-home-assistant-add-on)). With an older release, on HAOS give the broker and a login by hand ([Home Assistant](docs/guide/home-assistant.md)).
5. **Little editing in the web page.** Its settings are "Allow writes" and the Modbus client's pause, resume and restart; user quirks are added through the API only.
6. **No published image and no systemd service.** Docker builds the image on your computer ([route 1](#1-docker-compose)); without Docker the bridge runs in a terminal and stops when you close it.
7. **The PICS profile is not checked against your device.** Load `SM-000028.json` only for a FranklinWH aGate.
8. **No scheduler, tariffs, alerts or multi-device views,** and no pause from Home Assistant or on a schedule yet (issue #1). They are planned (phase P5 in [docs/design.md](docs/design.md)).
9. **The API is plain HTTP.** Keep it on `127.0.0.1` (the default), or on a network you trust.

## Prerequisites

**The device**, the Modbus TCP server the bridge reads. Write these down first:

| What | Example | Where to find it | Bridge option |
|---|---|---|---|
| Address | `192.0.2.10` | Your router's list of devices, or the device's app. Give it a fixed address (a DHCP reservation), or the bridge loses it when it moves. | `--device-host` |
| Port | `502` | The device's Modbus TCP setting. 502 is the standard; if the device says otherwise, use its port. | `--device-port` |
| Unit id | `1` | The device's Modbus setting; usually 1. | `--unit` |
| Modbus TCP turned on | — | The device's settings. On a FranklinWH aGate it is an installer setting. | — |
| SunSpec | — | The device's documentation. The bridge reads SunSpec models. | — |
| No other Modbus client | — | Stop any other integration that reads the same device. Many devices, the FranklinWH aGate among them, handle only one client. | — |

**The computer** that runs the bridge:

| What | Notes |
|---|---|
| Python 3.12 or newer | For route 2. Route 1 needs Docker or Podman instead. |
| A network path to the device | Checked below, before the first run. |
| For Home Assistant: an MQTT broker | Such as Home Assistant's Mosquitto add-on, with MQTT set up in Home Assistant, and a broker user for the bridge. |

### Before the first run: check the device answers

Run these from the computer that will run the bridge, with your device's address and port:

1. **Can the computer reach the device?**

   ```sh
   ping -c 3 192.0.2.10
   ```

   Replies with times mean yes. "100.0% packet loss" or "Request timeout" means the address is wrong, the device is off, or the network does not reach it. Some devices do not answer ping at all, so go on to step 2 either way.

2. **Does the Modbus TCP port answer?**

   ```sh
   nc -vz -G 3 192.0.2.10 502    # macOS
   nc -vz -w 3 192.0.2.10 502    # Linux
   ```

   - "succeeded" (macOS) or "open" (Linux): the port answers. Start the bridge.
   - "Connection refused": the device is there, but Modbus TCP is off or uses another port.
   - "timed out": wrong address, or the network does not reach it.

3. **Only then start the bridge**, with the same address and port.

## 1. Docker Compose

The repository has a `Dockerfile` and a `docker-compose.yml` that runs the bridge with MQTT and a Mosquitto broker. Both restart by themselves. The image is built on your computer; none is published yet. It was tested with Podman, which runs the same files; with Docker, use `docker compose` as below.

1. Get the files and make the data folders:

   ```sh
   git clone https://github.com/david2069/modbus-bridge.git
   cd modbus-bridge
   git checkout v0.3.0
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
~/modbus-bridge-venv/bin/pip install "git+https://github.com/david2069/modbus-bridge.git@v0.3.0"
```

`@v0.3.0` installs that release ([releases](https://github.com/david2069/modbus-bridge/releases)). Leave it out to install the latest `main`, which may hold changes that are not released yet.

### Run the bridge

The quirk sets and the PICS profile are installed with the package. This finds them:

```sh
PKG=$(~/modbus-bridge-venv/bin/python -c "import modbus_bridge, os; print(os.path.dirname(modbus_bridge.__file__))")
```

Start the bridge. Replace `192.0.2.10` with your device's address:

```sh
~/modbus-bridge-venv/bin/modbus-bridge run \
  --device-host 192.0.2.10 --device-port 502 --unit 1 \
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
| `--log-level` | `info` | `info` gives a short log: one line per device with its quirks summed up. `debug` adds every quirk with its reason and source, the Modbus library's lines and each web request. `warning` shows only problems. |

`modbus-bridge run --help` lists every option, and `modbus-bridge version` shows the installed version. The older form `python -m modbus_bridge.serve` still works.

When it is ready, the log says `Web page: http://127.0.0.1:8080/ui`. The bare address, `http://127.0.0.1:8080/`, opens the same page.

On start, the bridge reads every model three times to see which points the device implements. That took a few seconds on the emulator; a real device may be slower. Stop it with Ctrl-C.

## 3. Home Assistant add-on

From release 0.2.0, on Home Assistant OS or Supervised. Home Assistant builds the add-on on your machine from this repository's release tag; no image is downloaded.

1. **Settings → Add-ons → Add-on Store → ⋮ → Repositories**, add `https://github.com/david2069/modbus-bridge`.
2. Install **Modbus Connection Bridge**, set `device_host` (and `pics: SM-000028` for a FranklinWH aGate) on its **Configuration** tab, and start it.
3. Open **Modbus ConBridge** in the sidebar.

The add-on's own page (`addon/DOCS.md`) lists its options. The broker comes from the Mosquitto broker add-on through the Supervisor. Settings, the control log and the logs are kept in the add-on's `/data`. Security is off and port 8080 is closed; see that page before opening it.

## Settings from environment variables

Each option of `modbus-bridge run` can also be given as an environment variable, which suits Docker and Compose. The name is the option's in capitals, with `_` for `-`, and no prefix, as both sibling bridges name theirs:

| Option | Variable | Example |
|---|---|---|
| `--device-host` | `DEVICE_HOST` | `DEVICE_HOST=192.0.2.10` |
| `--listen-port` | `LISTEN_PORT` | `LISTEN_PORT=8080` |
| `--mqtt` (on/off) | `MQTT` | `MQTT=true` (also `1`, `yes`, `on`; `false`, `0`, `no`, `off`) |
| `--quirks` (repeatable) | `QUIRKS` | `QUIRKS=/app/quirk_sets,/data/quirks` |

1. A flag on the command line wins over its variable. An empty variable counts as unset.
2. A value the bridge cannot read stops the start with the variable's name, for example `DEVICE_PORT='abc'`.
3. The start log names the variables used, without their values.
4. The MQTT password stays in a file: `MQTT_PASSWORD_FILE`.
5. `SECURITY` works as before ([Security](#security)).
6. General names such as `TIMEOUT`, `INTERVAL` and `SETTINGS` are read too; if your shell sets one for something else, the start log shows it.

`modbus-bridge run --help` lists every option.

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

## Security

A **Security** switch, named after the Direct Connect bridge's, decides whether the API and the web page ask for a sign-in. Here it is off by default, because the bridge is for testing (owner, 2026-12-05). It is simpler than Direct Connect's: "on" means one API token, not accounts; Direct Connect's is on for a new install and off for an upgraded one.

| | Security off (default) | Security on |
|---|---|---|
| Sign-in | None | The API token, from `--token-file` |
| Who can connect | Only the trusted networks: this computer and the private ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 127.0.0.0/8, fc00::/7, fe80::/10, ::1). Others get 403, logged once per address per 10 minutes. | Anyone who has the token |
| How to set it | Nothing to do | `SECURITY=on` in the environment, or `--security on`, which wins over `SECURITY` |

**With Security off, anyone on a trusted network can use the bridge, writes and pause included.** Writes still need `--settings` and **Allow writes** switched on for the device ([Writes](docs/guide/writes.md)). The bridge listens on `127.0.0.1` unless you give `--listen-host`, so by default only this computer can reach it.

To turn it on, make a token and give it to the bridge:

```sh
~/modbus-bridge-venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))" > ~/.modbus-bridge-token
chmod 600 ~/.modbus-bridge-token
~/modbus-bridge-venv/bin/modbus-bridge run --security on --token-file ~/.modbus-bridge-token …
```

The token is read from a file, so it does not show in the process list. The web page then asks for it, and keeps it for the browser tab only. API calls send it as `Authorization: Bearer <token>`. The start log says which applies, for example `Security: off (default): no sign-in; …`.

Docker Compose sets `SECURITY: "on"`, because its container listens on every interface; its token is `data/bridge/token` ([route 1](#1-docker-compose)).

## Try it without a device

The FranklinWH gateway emulator behaves like an aGate on your own computer:

```sh
python3.12 -m venv ~/emulator-venv
~/emulator-venv/bin/pip install franklinwh-gateway-emulator==0.3.3
~/emulator-venv/bin/franklinwh-emulator serve --host 127.0.0.1 --port 5502 --setup in-service --no-control
```

Then start the bridge as in [route 2](#2-python), with `--device-host 127.0.0.1 --device-port 5502` and the aGate PICS profile. If a port is in use, pick another; the emulator's own fleet page uses 5020–5119.

## Next steps

1. [The web page](docs/guide/web-page.md): the points, the quirks, the logs and the settings.
2. [Home Assistant](docs/guide/home-assistant.md): publish the device through MQTT.
3. [The API](docs/guide/api.md): the REST paths.
4. [Writes](docs/guide/writes.md): allow writes and write a point.
5. [Pause, resume and restart](docs/guide/pause.md): free the device for another Modbus client.
6. [Without the web page](docs/guide/without-web-page.md): set up and run the bridge from the command line and the API only.

## Upgrading

Read the [CHANGELOG](CHANGELOG.md) for the release first. Replace `v0.3.0` below with the new release's tag.

- **Docker Compose:** `git fetch --tags && git checkout v0.3.0`, then `docker compose up -d --build`.
- **Python:** stop the bridge (Ctrl-C), then:

  ```sh
  ~/modbus-bridge-venv/bin/pip install --upgrade "git+https://github.com/david2069/modbus-bridge.git@v0.3.0"
  ```

  Then start the bridge again. To follow `main` instead, leave out `@v0.3.0` and add `--force-reinstall`: `main` keeps the last release's version number until the next release.
- **What is kept:** the token file (if you made one), the settings folder (`--settings`, with the "Allow writes" switches, pauses and control logs) and the user-quirks folder (`--user-quirks`). They are outside the package. The control log moved from `control-<id>.jsonl` files into `modbus-bridge.db` in the same folder: the bridge copies the old files in by itself and leaves them as they are.

## Uninstalling

1. Stop the bridge: Ctrl-C, or `docker compose down`. With MQTT, the device is marked unavailable in Home Assistant as it stops.
2. **The Home Assistant entities stay until you remove them.** The bridge has no "unpublish" command yet. Its discovery messages are kept (retained) on the broker, so Home Assistant brings the device back after a restart unless they are removed:
   - with an MQTT client, publish an empty retained message to each topic under `homeassistant/sensor/` whose name starts with `modbus_bridge_`, and clear the topics under `modbus_bridge/` (these are the default names; with `--mqtt-prefix`, use yours);
   - then delete the device in Home Assistant under **Settings → Devices & services → MQTT**.
3. **Python:** delete the venv (`~/modbus-bridge-venv`). **Docker Compose:** `docker compose down -v`, then delete the folder, and the image `modbus-bridge:local` if you like.
4. Delete the token file if you made one, and the settings and user-quirks folders if you made them. The control logs are in the settings folder; keep a copy if you need the record.

## Troubleshooting

**"could not connect to …"** at start. The bridge did not reach the device's Modbus TCP port. Do the [checks before the first run](#before-the-first-run-check-the-device-answers): `ping`, then `nc`. The bridge keeps running and tries again every 30 s.

**A device shows unavailable, or `"ready": false`.** `/api/v1/devices` gives `last_error`. Check the address, port and unit, and that no other Modbus client is connected to the device: many devices, the aGate among them, take one client at a time. A device that cannot be read is tried again every 30 s ([Devices](#devices)).

**A device shows "paused until …".** Its Modbus connection was paused on purpose ([Pause](docs/guide/pause.md)). Resume it on the device's **Settings** tab, or wait for the time.

**No entities in Home Assistant.** Check that the bridge was started with `--mqtt` (or that the separate publisher runs), that its log has no broker error, and that Home Assistant's MQTT integration uses the same broker. A device that is not ready yet is published once it is; the log says "Device … is not ready".

**Writes or pause are refused with 403.** Both need the bridge started with `--settings DIR`, and writes need **Allow writes** on the device's **Settings** tab. The Docker Compose file does not have `--settings` yet; add `- --settings=/data/settings` to the `command` list.

**The web page asks for a token.** The bridge has Security on ([Security](#security)). Paste the token from the token file; the page keeps it for the browser tab only.

**"Not a trusted network" (403).** Security is off, and the address you connect from is not a private one. Connect from this computer or your own network, or turn Security on.

**"Address already in use" at start.** Another program has the port. Pick another with `--listen-port`.

## Where things are

| | |
|---|---|
| Web page | `http://127.0.0.1:8080/` or `/ui` (`--listen-host`, `--listen-port`) |
| REST API | `/api/v1/…`; the full list at `/docs` while the bridge runs ([The API](docs/guide/api.md)) |
| API token | Only with Security on: the file given with `--token-file`; `data/bridge/token` in Docker Compose |
| Settings and control log | The folder given with `--settings`: `settings.json`, `modbus-bridge.db` (the control log and the Logs tab's lines) and `mqtt-client-id` (the bridge device's MQTT client id). A `control-<id>.jsonl` from an older version is kept but no longer written |
| Your own quirks | The folder given with `--user-quirks` |
| Shipped quirk sets and PICS profiles | In the package: `$PKG/quirk_sets` and `$PKG/pics_profiles` ([route 2](#2-python)); `/app/quirk_sets` and `/app/pics_profiles` in Docker |
| Logs | The terminal the bridge runs in; `docker compose logs modbus-bridge` in Docker Compose. More detail with `--log-level debug`. |
| Docker Compose data | `data/bridge` (token, broker password) and `data/mosquitto` |
