# Modbus Connection Bridge

[![version](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdavid2069/modbus-bridge%2Fmain%2Fpyproject.toml&query=%24.project.version&label=version&color=blue)](https://github.com/david2069/modbus-bridge/blob/main/CHANGELOG.md)
[![Install smoke](https://img.shields.io/github/actions/workflow/status/david2069/modbus-bridge/install-smoke.yml?branch=main&label=build)](https://github.com/david2069/modbus-bridge/actions/workflows/install-smoke.yml)
[![Docs](https://img.shields.io/github/actions/workflow/status/david2069/modbus-bridge/docs.yml?branch=main&label=docs)](https://github.com/david2069/modbus-bridge/actions/workflows/docs.yml)

[![Home Assistant add-on](https://img.shields.io/badge/Home%20Assistant-add--on-41BDF5?logo=homeassistant&logoColor=white)](https://github.com/david2069/modbus-bridge/blob/main/INSTALL.md#3-home-assistant-add-on)
[![python](https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white)](https://github.com/david2069/modbus-bridge/blob/main/pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/david2069/modbus-bridge/blob/main/LICENSE)

**Modbus ConBridge**, or **MBCB** for short. Repository, package and command: `modbus-bridge`. Not to be confused with [FranklinWH Modbus Bridge](https://github.com/david2069/franklinwh-modbus-bridge), a sibling project for FranklinWH aGates only.

A bridge for Modbus TCP energy devices: batteries, and solar and hybrid inverters.

- It reads **SunSpec** models and **raw register maps** through [modbus-connection](https://pypi.org/project/modbus-connection/).
- It applies each maker's, model's and firmware's **quirks as data**.
- It publishes the results for Home Assistant and other consumers.

**[Install guide](INSTALL.md)** · [Docs site](https://david2069.github.io/modbus-bridge/) · [Design](docs/design.md)

**Status (2026-12-04):** early; tested against an emulator only. It reads SunSpec devices, several in one bridge, and feeds Home Assistant through MQTT. When you allow it, it writes a short list of points through its API. It can pause its Modbus connection so another client can use the device. There are no Home Assistant controls yet. [INSTALL.md](INSTALL.md) says what it does and does not do today.

**Scope:** the simple, common site. That means one battery system, perhaps with AC or DC solar.

## Quick start

You need:

1. Python 3.12 or newer.
2. A Modbus TCP device that speaks SunSpec, with its address, port (usually 502) and unit id (usually 1). The [prerequisites table](INSTALL.md#prerequisites) says where to find each.
3. No other Modbus client on that device while the bridge runs.

Check the device answers first, with your address and port:

```sh
ping -c 3 192.0.2.10
nc -vz -G 3 192.0.2.10 502    # macOS; on Linux: nc -vz -w 3 192.0.2.10 502
```

`nc` must say "succeeded" (or "open"). If not, see [the checks](INSTALL.md#before-the-first-run-check-the-device-answers) before going on.

Install:

```sh
python3.12 -m venv ~/modbus-bridge-venv
~/modbus-bridge-venv/bin/pip install "git+https://github.com/david2069/modbus-bridge.git@v0.1.0"
```

Run it. Replace `192.0.2.10` with your device's address:

```sh
PKG=$(~/modbus-bridge-venv/bin/python -c "import modbus_bridge, os; print(os.path.dirname(modbus_bridge.__file__))")
~/modbus-bridge-venv/bin/modbus-bridge run \
  --device-host 192.0.2.10 --device-port 502 --unit 1 \
  --quirks "$PKG/quirk_sets"
```

For a FranklinWH aGate, also add `--pics "$PKG/pics_profiles/SM-000028.json"`.

When the log says `Web page: http://127.0.0.1:8080/ui`, open <http://127.0.0.1:8080/>. There is no sign-in: Security is off by default, and only your own computer and private networks can connect ([Security](INSTALL.md#security)).

**No device?** The FranklinWH gateway emulator acts as an aGate on your own computer: see [Try it without a device](INSTALL.md#try-it-without-a-device).

**Everything else is in [INSTALL.md](INSTALL.md):** Docker Compose, several devices, upgrading, uninstalling and troubleshooting. Then the guide:
- [the web page](docs/guide/web-page.md);
- [Home Assistant through MQTT](docs/guide/home-assistant.md);
- [the API](docs/guide/api.md);
- [writes](docs/guide/writes.md);
- [pausing the Modbus connection](docs/guide/pause.md).

## Credits

- FranklinWH register knowledge: [david2069/franklinwh-modbus](https://github.com/david2069/franklinwh-modbus) (MIT).
- Vendor quirks will be imported from [hilman2/ha-sunspec2](https://github.com/hilman2/ha-sunspec2) (MIT), credited per file.

## Licence

MIT. See [LICENSE](LICENSE).
