# Test plan: settings from environment variables (alignment step 4, part 1)

Status: written on 2026-12-10, before the code and its tests. Results in section 5.

## 1. Purpose

Docker, Compose and a Home Assistant add-on give settings as environment variables; `modbus-bridge run` took them only as flags, except `SECURITY`. Baseline:

| | franklinwh-direct-connect-bridge c78271b `config.py` | franklinwh-modbus-bridge 4049fa9 `config/mqtt_broker.py` | This step |
|---|---|---|---|
| Names | the setting's name in capitals, no prefix (`FWH_HOST`, `MQTT_HOST`, `POLL_INTERVAL`) | the same (`MQTT_HOST`, `MQTT_PORT`, `MQTT_USERNAME`) | the option's name in capitals, `-` as `_`, no prefix: `--device-host` → `DEVICE_HOST` |
| Which settings | all of them (pydantic-settings) | the broker's | every option of `modbus-bridge run` |
| Empty variable | unset | unset | unset |
| Bad value | refused by pydantic: the start stops | skipped without a word (port) | the start stops, naming the variable (rule 8) |
| Order | settings file → environment | Settings page → environment | a flag wins over its variable, as `--security` over `SECURITY` already does |

Values: on/off options (`MQTT`, `ALLOW_WRITES`, `MQTT_TLS`) take `true/false`, `1/0`, `yes/no`, `on/off`; repeatable options (`QUIRKS`, `QUIRK_OFF`) take a comma-separated list. The start log names the variables used (names only, not values).

## 2. Setup

The project `.venv`; `serve.main`'s parser; a dict as the environment. No device, emulator or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `DEVICE_HOST`, `DEVICE_PORT`, `LISTEN_PORT`, `INTERVAL`, `PICS` set | Parsed with their types (str, int, float, Path) | Missing or wrong type |
| T2 | The same option as a flag too | The flag's value | The variable's |
| T3 | `MQTT=true`, `ALLOW_WRITES=0`, `MQTT_TLS=yes`; `MQTT=maybe` | true, false, true; `maybe` stops with a message naming `MQTT` | Any other |
| T4 | `QUIRKS=a,b`, `QUIRK_OFF=x` | `[Path(a), Path(b)]`, `["x"]`; a flag replaces, not adds | Wrong list |
| T5 | `DEVICE_PORT=abc`, `LOG_LEVEL=loud` | Stops, naming the variable and the value | Starts, or a default used |
| T6 | `DEVICE_HOST=""` | As unset | Empty host used |
| T7 | `SECURITY=on` | Still read by Security, with source `SECURITY` (unchanged) | Source changes |
| T8 | `main()` with variables set | One log line naming the variables used, no values | No line, or values in it |
| T9 | `--help` | Says a variable can set each option | Not said |
| T10 | Mutation checks: (a) no conversion of the type; (b) the variable wins over the flag; (c) a bad bool taken as false | T1/T5, T2, T3 fail | They pass |
| T11 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |
| Extra | On the emulator (0.3.3, 127.0.0.1:5502, stopped afterwards): `DEVICE_HOST`, `DEVICE_PORT`, `PICS`, `LISTEN_PORT` only, no flags | The device polls | It does not |

## 4. Not covered

1. `modbus-bridge mqtt` (the publisher on its own): flags only, as before. Its options `--prefix` and `--api-url` would be `PREFIX` and `API_URL`, too general to read from a shell.
2. A password in a variable (`MQTT_PASSWORD`, as both siblings have): the password stays in a file (`MQTT_PASSWORD_FILE`). Not asked for.
3. A general name such as `TIMEOUT`, `INTERVAL` or `SETTINGS` set in a shell for something else is read too; the start log names it.
4. The Home Assistant add-on: part 2.

## 5. Results

Run on 2026-12-10. All passed.

| # | Result |
|---|---|
| T1 | Pass. |
| T2 | Pass. |
| T3 | Pass: eight spellings; `maybe` stops with "MQTT='maybe': use true or false". |
| T4 | Pass. Found while writing the code: argparse adds a repeated flag to its default list, so `--quirks c` with `QUIRKS=a,b` gave a, b, c. A repeatable option now takes the variable's list only when no flag gives one. |
| T5 | Pass. |
| T6 | Pass. |
| T7 | Pass. |
| T8 | Pass. |
| T9 | Pass. |
| T10 | Pass. (a) No conversion: T4 and T5 fail (3 tests). T1 still passes, because argparse runs an option's type on a text default itself; T5 is the check. (b) The variable wins: 2 tests fail (T2, T4). (c) A bad bool taken as false: T3's `maybe` test fails. |
| T11 | Pass: 789 passed (two runs); ruff clean; 169 files formatted; `mkdocs build --strict` clean. |
| Extra | Pass. The emulator on 127.0.0.1:5502 (`--setup in-service --no-control`, stopped afterwards) reports itself as 0.3.4.d, the local checkout, not the 0.3.3 CI pins. With only `DEVICE_HOST`, `DEVICE_PORT`, `PICS`, `LISTEN_PORT` and `INTERVAL` set: ready, 422 implemented points, interval 2.0, no error; the log's first line was "Settings from the environment: DEVICE_HOST, DEVICE_PORT, PICS, INTERVAL, LISTEN_PORT". |
