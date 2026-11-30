# Test plan: INSTALL.md for the state on 2026-12-01

Status: written on 2026-12-01, before the run; run the same day. All passed, except that the offline mark in T3 was not seen in this run (section 5).

## 1. Purpose

The owner asked for a clear, dated install document, with screenshots of what the bridge does and does not do today (owner, 2026-12-01). The document must work as written: every command in it is run here, in a clean environment, against the emulator.

1. `INSTALL.md` at the repo root, dated 2026-12-01, covering:
   1. what is needed;
   2. install from GitHub;
   3. the API token file;
   4. running the bridge with the shipped quirk sets and the PICS profile;
   5. the web page;
   6. Home Assistant through MQTT;
   7. trying it with the emulator;
   8. what works today and what does not.
2. Screenshots in `docs/images/install/`, taken from the emulator. They show only emulator data: 127.0.0.1 addresses and the emulator's mock serial.
3. `README.md`: the wrong "no code yet" status is replaced with a link to `INSTALL.md`.

## 2. Setup

1. A new virtual environment in the session scratchpad (not the project `.venv`), Python 3.12.
2. The emulator from PyPI, `franklinwh-gateway-emulator==0.3.3`, in its own scratch environment, on 127.0.0.1:5122 with `--no-control`. Ports 5120 and 8080 are the owner's run and are left alone.
3. An MQTT broker for the HA step: `amqtt` in a scratch environment on 127.0.0.1:1884. No Home Assistant is run; the discovery messages on the broker are checked instead.
4. Headless Google Chrome on DevTools port 9223, driven by a scratch script, for the screenshots.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Follow `INSTALL.md` word for word in the new environment: install, token file, run the bridge against the emulator on 5122 (API on 8120) | Installs with no error; `/api/v1/health` gives `ok`; the device is ready; the shipped quirk sets are listed as applied | Any step fails or needs something the document does not say |
| T2 | Open `/ui`, sign in, take the screenshots | The pictures match what the document says they show; no address other than 127.0.0.1 and no serial other than the emulator's | Any not met |
| T3 | Run the MQTT step against the broker; read the broker's retained `homeassistant/#` topics | Discovery configs for the device appear, with states on the bridge's topics | None appear |
| T4 | Check each "does not do today" claim against the code (no writes, one device per process, no installed commands, quirks off by default, no service files) | Each claim holds | Any claim is wrong |
| T5 | `.venv/bin/pytest`, `ruff check .`, `ruff format --check .` | Unchanged: all pass | Any fails |
| T6 | Stop the emulator, bridge, publisher, broker and browser; check ports 5122, 8120, 1884 and 9223 | All free | Any in use |

## 4. Not covered

1. A real device (rule 6), a real Home Assistant, and other operating systems: the run is on macOS only.

## 5. Results

Run on 2026-12-01 on macOS with Python 3.12.15. `HOME` was set to a scratch folder, so the document's `~/` paths did not touch the owner's files.

| # | Result | Output |
|---|---|---|
| T1 | Pass | Installed from GitHub: `modbus-bridge @ git+https://github.com/david2069/modbus-bridge.git@83db9cf…`, with modbus-connection 4.12.8, tmodbus 1.1.0, fastapi 0.165.0 and aiomqtt 2.5.1. The emulator came from PyPI, franklinwh-gateway-emulator 0.3.3. Every command was run as written, with two changes: emulator port 5122 and `--listen-port 8120`, because 5020 and 8080 were taken (see below). The device was ready after 3 s: FranklinWH aGate X, V12R02B60D00, 422 implemented points. `health` gave `ok`. Sets applied: `franklinwh` and `franklinwh-v12r02b60d00`; `franklinwh-v10r01b04d00` was correctly not matched. `/docs` gave 200. |
| T2 | Pass | Three screenshots at 1400 px wide, headless Chrome: `ui-full-702.png` (702, full view), `ui-simple.png` (all points, simple view, 108) and `ui-quirks.png`. The page text holds no IPv4 address. The only serial is the emulator's `MOCK0000FC9FB6494384`. |
| T3 | Pass, one part not seen | The publisher sent "Snapshot: 453 points, 1358 messages". On the broker: 453 discovery configs, 108 enabled by default, 905 state topics, and availability `online`. `705.Crv[1].Pt[1].V` arrived with unit V and device class voltage, disabled by default. `713.SoC` arrived as %, battery, enabled. **Not seen:** after Ctrl-C, the scratch broker returned another retained topic instead of `offline`, so this run does not show the offline mark. It is covered by `tests/test_publisher_lifecycle.py`. |
| T4 | Pass | (1) No writes: no route or caller writes to a device. The only write calls are in generated SunSpec model code that nothing uses, and the 5 POST/PUT/DELETE routes are for user quirks. (2) One device: `serve.py` builds the app with one service. (3) No `[project.scripts]` in `pyproject.toml`. (4) `--quirks` defaults to none. (5) No Dockerfile, service file or add-on. (6) `mqtt.py` has no username, password or TLS options. (7) The PICS profile is not checked against the device: `pics.py` has no identity check. |
| T5 | Pass | `505 passed`; `All checks passed!`; 91 files already formatted |
| T6 | Pass | Emulator, bridge, publisher, broker and browser stopped; ports 5122, 8120, 1884 and 9223 free. The owner's run on 5120 and 8080 was not touched. |

**Found during the run:**

1. **The first emulator start failed:** port 5020 was already in use. Another session's emulator fleet page (`franklinwh-emulator ui`, started 2026-11-23) holds ports 5020–5119. My bridge had already started, so it read that fleet's emulator on 5020, read-only, for about 10 seconds before I stopped it. That was an emulator, not a real device. The run was then done on 5122.
2. **`INSTALL.md` said the first start takes about half a minute.** It took 3 s on the emulator, so the line now says "a few seconds".
