# Test plan: Q5, several devices in one bridge

Status: written on 2026-12-04, before the code; run the same day, all passed after one fix found in T3 (two devices with one serial, see section 5). Results are in section 5.

## 1. Purpose

Queue step Q5 (design.md, "Queue Q1–Q6"): one bridge serves several Modbus devices.

1. **`--devices FILE`:** a JSON file listing the devices, in place of `--device-host` and the other single-device options:

   ```json
   {"devices": [
     {"id": "agate", "host": "192.0.2.10", "port": 502, "unit": 1,
      "pics": "/app/pics_profiles/SM-000028.json", "quirk_off": []},
     {"id": "inverter", "host": "192.0.2.11"}
   ]}
   ```

   - `id` and `host` are required; `port` defaults to 502 and `unit` to 1; `pics` and `quirk_off` are optional.
   - A relative `pics` path is read from the file's folder.
   - An unknown key, a repeated id, a repeated host, port and unit, or an id other than letters, digits, `_` and `-` (at most 64) is refused at start (rule 8).
   - `--devices` together with `--device-host`, `--device-port`, `--unit`, `--device-id` or `--pics` is refused.
   - `--quirks`, `--quirk-off` (for every device), `--user-quirks` (one file per device, as now), `--interval` and `--timeout` stay global.
   - The single-device options work as before.
2. **Per device:** its own poller, quirks (matched to its own firmware), API paths, user quirks and Home Assistant device.
3. **Rule 7, one client per device:**
   - Devices at the same host and port (different units behind one gateway) share one Modbus connection and one lock. Only one request is on the wire at a time.
   - Devices at different addresses get their own connection and lock, and poll independently.
4. **MQTT:** `run --mqtt` runs one publisher per device, each with its own broker connection. That follows Direct Connect, and is needed because each device's "offline" last will belongs to its own connection. `modbus-bridge mqtt` accepts `--device-id` more than once, for the same reason. If any publisher fails, all stop and the process stops, as in Q2.
5. **Start-up:** the devices are set up one after another, then all start polling. Two devices that report the same serial are refused (added after T3, see section 5). If one cannot be reached at start, the log names it and the bridge stops, as today with one device. See "Not covered" 1.
6. `INSTALL.md` updated.

**Baseline (sibling bridges, checked on 2026-12-04 at franklinwh-direct-connect-bridge 69cc898 and franklinwh-modbus-bridge d852dc1):**

| | Direct Connect | Modbus Bridge | modbus-bridge (Q5) |
|---|---|---|---|
| Where devices are kept | a gateway list in its settings store | a `gateways` database table; the first one made from the environment | a JSON file given with `--devices`; the single-device options still work |
| Add or change a device | at run time, from the web page or API | at run time, from the web page or API | edit the file and restart; run-time editing waits for the setup wizard ("Left for later") |
| One instance per device | one poller and one MQTT publisher per gateway | a registry of gateway instances | one service, poller and MQTT publisher per device |
| Same address, several units | — | — | one shared connection and lock (rule 7) |

## 2. Setup

1. The project `.venv`.
2. Live: two emulators on 127.0.0.1:5122 (profile `agate-v12r02b60d00-candidate`) and 127.0.0.1:5123 (profile `agate-v12r02b65d00-candidate`), both `--no-control`. The bridge API on 127.0.0.1:8120. `amqtt` 0.12.2 with a login on 127.0.0.1:1885, as in Q1. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) the devices file is read, with defaults and a relative `pics`; (2) each refusal in item 1 gives a clear message; (3) the single-device options give the same one device as before; (4) two units at one address share one connection and one lock, and different addresses do not; (5) with a shared lock, two services never read at the same time; (6) one in-process publisher per device, and one failing stops all with exit code 1; (7) `modbus-bridge mqtt --device-id a --device-id b` runs two publishers. To check the tests can fail: give each device its own lock even at a shared address. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | One bridge with `--devices` for both emulators and `--mqtt` | `/api/v1/devices` lists both, each with its own serial and firmware (B60 and B65). Each device's quirk sets match its firmware: the B65 volt-var quirk only on the B65 device. Each device's points have values. The broker holds two Home Assistant devices, each `online`. | Any not met |
| T4 | Stop one emulator (5123) for 20 s, then start it again | The other device keeps its values; the stopped one goes unavailable and then comes back; the bridge keeps running | The other device is affected, or the bridge stops |
| T5 | SIGTERM to the bridge | Both devices `offline` on the broker; it stops within 10 s; no traceback | Any not met |
| T6 | A devices file with a repeated id, then one with an unknown key | Each refused at start with a clear message, exit code 2; the API port never opens | Starts anyway |
| T7 | Stop everything | Ports 5122, 5123, 8120 and 1885 free; owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. **A device that cannot be reached at start stops the whole bridge.** With several devices that matters more than with one: one device off at start keeps the others from being served. The bridge says which device it is and stops, so nothing is hidden. Waiting and retrying that one device while serving the others is a separate step, for the owner to decide. Done in Q5b (`q5b-device-down-at-start.md`).
2. Adding or changing devices while the bridge runs (needs the setup wizard).
3. Two units behind one real gateway: the emulator has one unit, so the shared connection is tested with fakes only (T1 (4) and (5)).
4. Docker with several devices: the same options; not run again.

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15, uvicorn 0.54.0; broker amqtt 0.12.2 with a login on 1885; emulators on 5122 (`agate-v12r02b60d00-candidate`) and 5123 (`agate-v12r02b65d00-candidate`); API on 8120.

**Found in T3 and fixed:** both emulators report the same serial by default (`MOCK0000FC9FB6494384`). The bridge served both, and both publishers used the same Home Assistant device, entity ids and MQTT client name, so HA would have merged two devices into one and mixed their values, with no warning. Real devices have different serials, but nothing stopped it. **Fix:** after setting up the devices, the bridge refuses to start when two report the same serial; the log names both devices and their addresses (rule 8). Tested in T1 and live (below). The B65 emulator was then started with its own serial (`--serial`).

**Checked and withdrawn:** I suspected a Q2 gap, that a failed start-up ended with exit code 0. It does not: uvicorn's server exits with code 3 itself. A test now covers it; no code change.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `583 passed` (32 new in `tests/test_devices_q5.py`; 3 older tests given `devices=None`; the Q2 test of `publisher_args` updated to the new list of ids). Checked they can fail: each device given its own lock gave 1 failure; put back. |
| T2 | Pass | `All checks passed!`, 102 files already formatted |
| T3 | Pass, after the fix | Same serial: "Devices agate-b60 (127.0.0.1:5122 unit 1) and agate-b65 (127.0.0.1:5123 unit 1) report the same serial MOCK0000FC9FB6494384; Home Assistant would merge them into one device", exit code 3, port never opened, nothing published. With two serials: `/devices` lists agate-b60 (V12R02B60D00) and agate-b65 (V12R02B65D00, serial MOCK00000000B6500002). Quirk sets: `franklinwh` + `franklinwh-v12r02b60d00`, and `franklinwh` + `franklinwh-v12r02b65d00`. The volt-var quirk `fwh-fw12-q-705-v` is on B60 only and `fwh-fw12b65-q-705-v` on B65 only, with `705.Crv[1].Pt[1].V` = 207.0 V on B65. Each device 451 of 453 points with values. The broker holds 906 configs (two devices of 453), each with `origin`, and both availabilities `online`. |
| T4 | Pass | B65 emulator stopped: B60 kept 451 values, B65 went to 0, the bridge kept running ("Device agate-b65 not checked after a reconnect … could not connect to 127.0.0.1:5123"). Started again: B65 back to 451. |
| T5 | Pass | SIGTERM: stopped within 1 s; "Device marked offline" twice; both availabilities `offline`; no traceback. |
| T6 | Pass | Repeated id: "Error: device id 'a' is given twice", exit code 2. Unknown key: "Error: device 1: unknown key(s) colour", exit code 2. Port 8120 never opened. |
| T7 | Pass | Configs cleared; emulators, broker and bridge stopped; ports 5122, 5123, 8120 and 1885 free; no traceback in any log. The owner's 5120 and 8080 untouched. |

`INSTALL.md`: `--devices` in section 4; "does not do" item 2 changed to "devices are set at start".
