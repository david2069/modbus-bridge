# Test plan: Q2, one command to run it

Status: written on 2026-12-04, before the code; run the same day, all passed (T5 with a corrected exit code, see there). Results are in section 5.

## 1. Purpose

Queue step Q2 (design.md, "Queue Q1–Q6"). Like the two FranklinWH bridges, which both have an installed command and publish MQTT inside the bridge process:

1. **Installed command:** `pip install` gives `modbus-bridge`, with two subcommands:
   - `modbus-bridge run …`: the REST API, the same options as `python -m modbus_bridge.serve`;
   - `modbus-bridge mqtt …`: the separate publisher, the same options as `python -m modbus_bridge.mqtt`;
   - `modbus-bridge version` (and `--version`): the installed version.

   The `python -m` forms keep working.
2. **Publisher in the same process (optional):** `modbus-bridge run --mqtt` also runs the MQTT publisher, with the broker options from Q1 (`--mqtt-host`, `--mqtt-port`, `--mqtt-username`, `--mqtt-password-file`, `--mqtt-tls`, `--mqtt-ca-file`) and `--mqtt-prefix`.
   - The publisher is the same code as the separate one. It reads the API over the loopback address, using the first token in the token file. A listen address of `0.0.0.0` becomes `127.0.0.1`, and `::` becomes `::1`.
   - It starts only once the API is listening.
   - On Ctrl-C or SIGTERM it stops first: the device is marked offline in HA, then the API closes.
   - Broker settings are checked before the API starts. Bad settings stop start-up with a clear message.
   - A broker option without `--mqtt` is refused, not ignored (rule 8).
   - If the publisher stops with an error (for example the device reports another serial), the whole process stops with exit code 1. It does not keep serving with MQTT silently gone.
3. **Separate publisher stays.** One small change: it now uses the first token in a token file of several lines, as the API does. Before, it sent all the lines as one token.
4. `INSTALL.md` is updated to match, with a new date.

**Baseline (sibling bridges, checked on 2026-12-04 at franklinwh-direct-connect-bridge 69cc898 and franklinwh-modbus-bridge d852dc1):**

| | Direct Connect | Modbus Bridge | modbus-bridge (Q2) |
|---|---|---|---|
| Command | `franklinwh-direct-connect-bridge` (alias `fwh-dcb`) | `bridge` | `modbus-bridge`: the full name, as DC; `bridge` alone could clash with other programs |
| Start the bridge | `… run` (also the default) | `bridge run` | `modbus-bridge run`; no default, as `run` needs the device address |
| Version | none | `bridge version` | `modbus-bridge version` and `--version` |
| MQTT in the bridge process | yes, off until `mqtt_enabled` | yes, on when a broker is set or found | yes, off until `--mqtt`, as DC |
| Separate publisher | none | none | kept (`modbus-bridge mqtt`), so it can run on another machine |
| No broker at start | — | keeps running, waits for the Supervisor's broker | stops with an error; waiting comes in Q4 |

## 2. Setup

1. The project `.venv`, reinstalled with `pip install -e .` so the command exists.
2. For the live steps: the emulator on 127.0.0.1:5122 with `--no-control`, profile `agate-v12r02b60d00-candidate`; the bridge API on 127.0.0.1:8120; `amqtt` 0.12.2 on 127.0.0.1:1885 with a login, as in Q1. Ports 5120 and 8080 are the owner's run and are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) `modbus-bridge run`, `mqtt` and `version` reach the right code with the given options, and the help and an unknown subcommand behave; (2) the loopback address for each listen address; (3) a broker option without `--mqtt` is refused, and bad broker settings stop start-up before the API starts; (4) with a real uvicorn on a free port, the publisher starts only after the API answers, and is stopped before the server closes; (5) a publisher that fails stops the server and gives exit code 1; (6) the first token is used from a file of several lines. To check the tests can fail: start the publisher before the API listens. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .` and `ruff format --check .` | No problems | Any problem |
| T3 | `modbus-bridge version`, `modbus-bridge --version`, `modbus-bridge run --help`, `modbus-bridge mqtt --help` from the venv | The version, and each subcommand's own options | Any missing or wrong |
| T4 | `modbus-bridge run --mqtt …` against the emulator and the broker with a login | One process: the API answers, and the broker gets the discovery configs (with `origin`) and states. No "API not reachable" warning at start | Any not met |
| T5 | SIGTERM to that process | The device's availability topic becomes `offline`; the process exits with 0 within 10 s; no traceback | Hangs, no offline, or traceback |
| T6 | `modbus-bridge run --mqtt-host 127.0.0.1 …` (no `--mqtt`), then `--mqtt` with a wrong password file path | Both refused at start with a clear message and exit code 2; the API port never opens | Starts anyway |
| T7 | Stop everything; check ports 5122, 8120 and 1885 | All free; owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. Docker and the HA add-on (Q3, Q4).
2. Waiting for a broker that appears later on HAOS. Today, with `--mqtt` and no broker, start-up stops with an error. Planned for Q4.
3. Several devices in one process (Q5).

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15, uvicorn 0.54.0, aiomqtt 2.5.1; broker amqtt 0.12.2 with a password file on 1885; emulator `agate-v12r02b60d00-candidate` on 5122; API on 8120.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `551 passed` (20 new in `tests/test_cli_q2.py`). Checked they can fail: the publisher started 0.2 s before the API listens gave 1 failure ("All connection attempts failed"); put back. |
| T2 | Pass | `All checks passed!`, 98 files already formatted |
| T3 | Pass | `modbus-bridge version` and `--version`: `modbus-bridge 0.0.1`. `run --help` lists the bridge options and the MQTT options; with no command: the list of commands and exit code 2. |
| T4 | Pass | One process. The API answered 200. The log has "Uvicorn running" first, then "MQTT broker: 127.0.0.1:1885, as 'bridge', no TLS, from options" and "Snapshot: 453 points, 1358 messages"; no "API not reachable". The broker holds 453 configs with `origin` = modbus-bridge 0.0.1, and the device availability is `online`. |
| T5 | Pass, with the exit code corrected | SIGTERM: "Device marked offline", then "Shutting down" and "Application shutdown complete"; exited after 1 s; availability `offline`; no traceback. **The exit code was 143, not 0.** That is uvicorn's standard: after a clean shutdown it raises the signal again, so the code says "stopped by SIGTERM". `python -m modbus_bridge.serve` did the same before Q2. The pass rule was wrong, not the bridge; 143 is what Docker and systemd expect for a stop. |
| T6 | Pass | `--mqtt-host` without `--mqtt`: "Error: The MQTT options need --mqtt", exit code 2. `--mqtt` with a missing password file: "Error: [Errno 2] No such file or directory: …", exit code 2. Port 8120 never opened. |
| T7 | Pass | Configs cleared from the broker; bridge, emulator and broker stopped; ports 5122, 8120 and 1885 free; no traceback in any log. The owner's run on 5120 and 8080 was not touched. |

`INSTALL.md` updated: `modbus-bridge run`, `run --mqtt`, `modbus-bridge mqtt`, `version`, and the "does not do" list without "no installed commands".
