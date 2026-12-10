# Test plan: #69, the add-on keeps SUPERVISOR_TOKEN

Status: written on 2026-12-10, after the G1 run (#67) that found it. Results in section 5.

## 1. Purpose

On HAOS the add-on stopped at start with "No MQTT broker" while `mqtt: true` (the default) and Mosquitto were installed. The HA base image starts `CMD` under s6-overlay, which resets the environment, so `SUPERVISOR_TOKEN` never reached `modbus_bridge.addon` and the broker lookup. franklinwh-modbus-bridge starts its `run.sh` with `#!/usr/bin/with-contenv bashio`; this change starts `CMD` with `/usr/bin/with-contenv` the same way.

## 2. Setup

The project `.venv`; the HAOS test VM (`~/dev/haos-qemu`, HAOS 18.4, Core and Supervisor 2026.12.0, aarch64, Mosquitto) with `tools/haos_acceptance.py` from #67; the emulator on the host (rule 6), stopped afterwards.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `test_cmd_keeps_the_container_environment` | The Dockerfile's only `CMD` starts with `/usr/bin/with-contenv` | Other |
| T2 | Mutation: the old `CMD` | T1 fails | Passes |
| T3 | G1 on the VM: the add-on from this commit, `BRIDGE_REF` this commit | It starts; the broker comes from the Supervisor; Home Assistant has the device and its entities have values | Any fails |
| T4 | G1 with main's Dockerfile | The add-on stops with "No MQTT broker" and G1 fails | G1 passes |
| T5 | Full suite, ruff, `mkdocs build --strict` | Pass, clean | Any |

## 4. Not covered

1. amd64 HAOS (the VM is aarch64); CI's add-on job runs with `mqtt: false` and no Supervisor, so it does not see this.
2. `mqtt: false` on HAOS: unchanged path (no broker lookup).

## 5. Results

Run on 2026-12-10. All passed.

| # | Result |
|---|---|
| T1 | Pass. |
| T2 | Pass: with the old `CMD`, T1 fails. |
| T3 | Pass: G1 37/38 (the one failure is #68, the favicon). Log: "MQTT broker: core-mosquitto:1883, as 'addons', no TLS, from the Home Assistant Supervisor"; 110 entities, all with values. |
| T4 | Pass: G1 5/15; the add-on log's "Error: No MQTT broker: give --mqtt-host, or run on HAOS where the Supervisor provides one". |
| T5 | Pass: 806 passed; ruff clean, 174 files formatted; `mkdocs build --strict` clean. |
